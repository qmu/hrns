"""One registered real-model Web to saved-browser-plan integration attempt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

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
    if IMAGE!=plan['image']:parser.error('HRNS_NATIVE_PIPELINE_IMAGE must match the frozen image')
    if digest(plan['binary'])!=plan['binary_sha256']:
        parser.error('frozen binary changed')
    evidence=ROOT/plan['evidence']
    with evidence.open('x') as stream:json.dump({'status':'running','plan_sha256':digest(args.plan)},stream)
    report={'status':'failed','plan_sha256':digest(args.plan),'passed':False,
            'limitations':plan['limitations']}
    start=time.monotonic();fixture=None;web=None
    try:
        NativeBrowserTests.setUpClass()
        fixture=NativeBrowserTests('test_saved_browser_plan_executes_exact_native_steps')
        fixture.setUp()
        fixture.config.write_text(json.dumps({'secret_broker':str(fixture.policy),
            'docker':{'program':plan['docker_program'],'images':[plan['image']],
                      'browser':{'image':plan['image'],'program':plan['chromium_program']}},
            **plan['worker_config']}))
        fixture.server.release.set()
        web=Server(fixture.base,extra=['--config',str(fixture.config)],binary=plan['binary'],home=Path.home())
        browser_plan={'action':'portal','steps':[
            {'op':'navigate','url':fixture.origin+'/login'},{'op':'snapshot'}]}
        saved=web.api('/api/browser/plan',{'path':plan['plan_path'],'plan':browser_plan,'sha256':None})
        started=web.api('/api/run',{'prompt':plan['prompt']})
        deadline=time.monotonic()+plan['wall_seconds'];status=None
        while time.monotonic()<deadline:
            status=web.api('/api/sessions')['status']
            if not status['active']:break
            time.sleep(0.1)
        events=web.api('/api/events?session=main')['events']
        calls=[e for e in events if e.get('type')=='tool_end' and e.get('name')=='browser_run']
        result=json.loads(calls[0]['result']) if len(calls)==1 else {}
        browser=json.loads(result['report']) if result.get('report') else {}
        budgets=list(fixture.base.glob('hrns-terminal-*/broker/budget.json'))
        usage=json.loads(budgets[0].read_text()) if len(budgets)==1 else {}
        checks={'plan_saved':saved.get('saved') is True,
            'web_started':started.get('started') is True,
            'worker_finished':status is not None and status.get('active') is False and status.get('exit_code')==0,
            'one_browser_call':len(calls)==1,
            'native_browser_completed':result.get('exit_code')==0 and browser.get('status')=='completed',
            'saved_steps_executed':[s.get('op') for s in browser.get('steps',[])]==['navigate','snapshot'],
            'observed_button':browser.get('steps',[{},{}])[1].get('result',{}).get('buttons',[{}])[0].get('id')=='submit' if len(browser.get('steps',[]))>1 else False,
            'no_approval':not any(e.get('type')=='approval_needed' for e in events),
            'model_used':usage.get('requests',0)>0 and usage.get('policy',{}).get('model')==plan['model'],
            'source_unchanged':all(digest(ROOT/name)==expected for name,expected in plan['source_sha256'].items())}
        report.update(checks=checks,usage={k:usage.get(k) for k in ('requests','tokens','estimated')},
                      worker_exit=status.get('exit_code') if status else None,
                      event_types=[e.get('type') for e in events],
                      browser_failure_kind=result.get('failure_kind'),
                      browser_stopped_at=result.get('stopped_at'))
        report['passed']=all(checks.values())
        report['status']='passed' if report['passed'] else 'failed'
    except Exception as error:
        report['error_type']=type(error).__name__
    finally:
        if web:web.close()
        if fixture:fixture.doCleanups()
        NativeBrowserTests.tearDownClass()
        report['wall_seconds']=round(time.monotonic()-start,3)
        evidence.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__=='__main__':main()
