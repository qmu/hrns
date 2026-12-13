"""One distinct real-model Workflow to three-step Browser plan and visible final."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from playwright.sync_api import sync_playwright, expect
from test_native_browser import IMAGE, NativeBrowserTests
from test_native_web import Server

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    relative=args.plan.resolve().relative_to(ROOT)
    if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():
        parser.error('plan must match upstream before inference')
    for name,expected in plan['source_sha256'].items():
        if digest(ROOT/name)!=expected:parser.error('frozen source changed: '+name)
    if IMAGE!=plan['image']:parser.error('browser image differs from frozen plan')
    if digest(plan['binary'])!=plan['binary_sha256']:parser.error('frozen binary changed')
    if os.environ.get('HRNS_WEB_BROWSER')!=plan['ui_chromium']:
        parser.error('UI Chromium differs from frozen plan')
    evidence=ROOT/plan['evidence']
    with evidence.open('x') as stream:json.dump({'status':'running','plan_sha256':digest(args.plan)},stream)
    report={'status':'failed','passed':False,'plan_sha256':digest(args.plan),
            'limitations':plan['limitations']}
    start=time.monotonic();fixture=None;web=None;stage='fixture_setup'
    try:
        NativeBrowserTests.setUpClass()
        fixture=NativeBrowserTests('test_saved_browser_plan_executes_exact_native_steps')
        fixture.setUp()
        fixture.config.write_text(json.dumps({'secret_broker':str(fixture.policy),
            'docker':{'program':plan['docker_program'],'images':[plan['image']],
                      'browser':{'image':plan['image'],'program':plan['chromium_program']}},
            **plan['worker_config']}))
        fixture.server.release.set()
        web=Server(fixture.base,extra=['--config',str(fixture.config)],
            binary=plan['binary'],home=Path.home())
        stage='ui_open'
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=plan['ui_chromium'],headless=True)
            try:
                page=browser.new_page(viewport={'width':1280,'height':900})
                errors=[];writes=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('request',lambda request:writes.append(request.url)
                    if request.method=='POST' and '/api/browser/plan' in request.url else None)
                page.goto(web.url.geturl())
                page.get_by_role('button',name='Workflow',exact=True).click()
                page.locator('[data-state="explore"]').click()
                page.locator('#flow-tools').fill('browser_run')
                page.get_by_role('button',name='Save workflow',exact=True).click()
                expect(page.locator('#flow-status')).to_have_text(re.compile(r'^Saved;'))
                saved_flow=web.api('/api/flow')['flow']
                page.get_by_role('button',name='Browser',exact=True).click()
                page.get_by_role('button',name='New plan',exact=True).click()
                page.locator('#browser-path').fill(plan['plan_path'])
                page.locator('#browser-action').fill('portal')
                page.locator('#browser-url').fill(fixture.origin+'/login')
                page.get_by_role('button',name='+ Operation',exact=True).click()
                page.locator('#browser-op').select_option('fill')
                page.locator('#browser-selector').fill('#user')
                page.locator('#browser-value').fill('alice')
                page.get_by_role('button',name='+ Operation',exact=True).click()
                stage='ui_save_and_use'
                page.get_by_role('button',name='Use in Session',exact=True).click()
                expect(page.locator('#prompt')).to_have_value(re.compile('plan_sha256 "[0-9a-f]{64}"'))
                composer=page.locator('#prompt').input_value()
                saved=web.api('/api/browser/plan?path='+plan['plan_path'])
                ui_hash=re.search(r'plan_sha256 "([0-9a-f]{64})"',composer)
                page.locator('#prompt').fill(composer+' '+plan['prompt_suffix'])
                stage='model_run'
                page.get_by_role('button',name='Run',exact=True).click()
                expect(page.locator('#prompt')).to_have_value('',timeout=10000)
                deadline=time.monotonic()+plan['wall_seconds'];status=None
                while time.monotonic()<deadline:
                    status=web.api('/api/sessions')['status']
                    if not status['active']:break
                    time.sleep(.1)
                events=web.api('/api/events?session=main')['events']
                flow_events=[e for e in events if e.get('type')=='flow_definition']
                calls=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='browser_run']
                result=json.loads(calls[0]['result']) if len(calls)==1 else {}
                browser_result=json.loads(result['report']) if result.get('report') else {}
                steps=browser_result.get('steps',[])
                buttons=steps[2].get('result',{}).get('buttons',[]) if len(steps)>2 else []
                done=[e.get('text') for e in events if e.get('type')=='done'
                    and isinstance(e.get('text'),str)]
                final=done[-1] if done else None
                visible_final=page.locator('#log .ev.done').last.inner_text(timeout=10000) if done else None
                budgets=list(fixture.base.glob('hrns-terminal-*/broker/budget.json'))
                usage=json.loads(budgets[0].read_text()) if len(budgets)==1 else {}
                checks={
                    'workflow_saved_browser_only':saved_flow['states']['explore']['tools']==['browser_run'],
                    'worker_used_saved_workflow':bool(flow_events) and flow_events[-1]['flow']['states']['explore']['tools']==['browser_run'],
                    'ui_saved_once':len(writes)==1 and saved['sha256']==digest(fixture.root/plan['plan_path']),
                    'ui_composer_pinned':bool(ui_hash) and ui_hash.group(1)==saved['sha256'],
                    'ui_started_worker':any(e.get('type')=='run_start' for e in events),
                    'worker_finished':status is not None and status.get('active') is False and status.get('exit_code')==0,
                    'one_browser_call':len(calls)==1,
                    'native_browser_completed':result.get('exit_code')==0 and browser_result.get('status')=='completed',
                    'saved_steps_executed':[s.get('op') for s in steps]==['navigate','fill','snapshot'],
                    'fill_succeeded':len(steps)>1 and steps[1].get('op')=='fill'
                        and isinstance(steps[1].get('result'),dict),
                    'snapshot_button':bool(buttons) and buttons[0].get('id')=='submit',
                    'final_answer':bool(final) and 'submit' in final.lower(),
                    'final_visible_in_ui':bool(visible_final) and 'submit' in visible_final.lower(),
                    'no_approval':not any(e.get('type')=='approval_needed' for e in events),
                    'model_used':usage.get('requests',0)>0 and usage.get('policy',{}).get('model')==plan['model'],
                    'no_ui_errors':not errors,
                    'source_unchanged':all(digest(ROOT/name)==expected for name,expected in plan['source_sha256'].items())}
                report.update(checks=checks,usage={k:usage.get(k) for k in ('requests','tokens','estimated')},
                    worker_exit=status.get('exit_code') if status else None,event_types=[e.get('type') for e in events],
                    browser_failure_kind=result.get('failure_kind'),final_answer=final[:500] if final else None,
                    visible_final=visible_final[:500] if visible_final else None)
                report['passed']=all(checks.values())
                report['status']='passed' if report['passed'] else 'failed'
            finally:browser.close()
    except Exception as error:
        report['error_type']=type(error).__name__
        report['error_stage']=stage
    finally:
        if web:web.close()
        if fixture:fixture.doCleanups()
        NativeBrowserTests.tearDownClass()
        report['wall_seconds']=round(time.monotonic()-start,3)
        evidence.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__=='__main__':main()
