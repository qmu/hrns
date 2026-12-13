"""Registered real-browser -> durable queue -> native inference/pipeline integration."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
from urllib.parse import urlsplit, parse_qs
from receipt_io import read_receipt

ROOT=Path(__file__).resolve().parents[1]
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--preflight',action='store_true')
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    if not args.preflight:
        relative=args.plan.resolve().relative_to(ROOT)
        if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT)!=args.plan.read_bytes():
            parser.error('plan must match upstream')
        for path,sha in plan['source_sha256'].items():
            if digest(ROOT/path)!=sha:parser.error('frozen source changed: '+path)
    if digest(plan['binary'])!=plan['binary_sha256']:parser.error('frozen binary changed')
    output=ROOT/(plan['preflight_evidence'] if args.preflight else plan['evidence'])
    with output.open('x') as stream:json.dump(dict(status='running'),stream)
    base=Path(tempfile.mkdtemp(prefix='hwq-live-',dir='/tmp')).resolve();base.chmod(0o700)
    root=base/'workspace';root.mkdir(mode=0o700);queue=base/'queue'
    (root/'pipeline.json').write_text(json.dumps(plan['specification']))
    (root/'invoices.csv').write_text(plan['input'])
    config=base/'config.json';config.write_text(json.dumps(plan['worker_config']))
    env=dict(os.environ,PATH='',TMPDIR=str(base))
    for key in ['HRNS_MODEL','HRNS_BASE_URL','HRNS_API_KEY','HRNS_API_KEY_FILE']:env.pop(key,None)
    common=[plan['binary'],'--root',str(root),'--config',str(config)]
    if args.preflight:
        fixture=base/'fixture.json';fixture.write_text(json.dumps(plan['fixture']))
        common+=['--fixture',str(fixture)]
    services=[];files=[];started=time.monotonic()
    report=dict(status='failed',passed=False,preflight=args.preflight,plan_sha256=digest(args.plan),protected_directory=str(base),limitations=plan['limitations'])
    def start_web():
        err=(base/('web-'+str(len(services))+'.stderr')).open('wb');files.append(err)
        read_fd, write_fd = os.pipe()
        try:
            try:
                proc=subprocess.Popen(common+['--web','--web-queue',str(queue),'--web-link-fd',str(write_fd)],
                    stdout=subprocess.PIPE,stderr=err,env=env,pass_fds=(write_fd,))
                services.append(proc)
            finally:
                os.close(write_fd)
            if not select.select([read_fd],[],[],10)[0]:raise RuntimeError('Web startup timeout')
            raw = os.read(read_fd, 512)
            if not raw:raise RuntimeError('Web startup failed')
            return urlsplit(json.loads(raw)['local'])
        finally:
            os.close(read_fd)
    def api(url,path,*,token=None,payload=None):
        conn=http.client.HTTPConnection('127.0.0.1',url.port,timeout=10)
        headers={}
        if token:headers['Authorization']='Bearer '+token
        if payload is not None:
            headers.update({'Content-Type':'application/json','Origin':f'{url.scheme}://{url.netloc}'})
        try:
            conn.request('GET' if payload is None else 'POST',path,
                body=None if payload is None else json.dumps(payload),headers=headers)
            response=conn.getresponse();body=response.read()
            if response.status!=200:raise RuntimeError('API status '+str(response.status))
            return json.loads(body)
        finally:
            conn.close()
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
    try:
        from playwright.sync_api import sync_playwright, expect
        url=start_web()
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=plan['browser'],headless=True)
            try:
                page=browser.new_page(viewport=dict(width=1500,height=1000));page.set_default_timeout(15000)
                page.goto(url.geturl());page.get_by_role('button',name='Pipelines',exact=True).click()
                expect(page.locator('#pipeline-step-id')).to_have_value('sum')
                page.locator('#pipeline-model').fill(plan['child_model'])
                page.get_by_text('Inputs, memory and limits',exact=True).click()
                page.locator('#pipeline-inputs').fill(json.dumps([dict(plan['input_mapping'])]))
                page.get_by_role('button',name='Save and queue',exact=True).click()
                expect(page.locator('#view-fleet')).to_be_visible()
                job=page.locator('#pipeline-queue').get_attribute('data-job-id')
                if not job:raise RuntimeError('queued job id missing')
                snapshot='pipeline-jobs/'+job+'.json';report['job_id']=job
                captured=json.loads((root/snapshot).read_text())
                checks=dict(edited_model=captured['steps'][0]['model']==plan['child_model'],
                    edited_inputs=captured['steps'][0]['inputs']==[plan['input_mapping']])
                changed=json.loads((root/'pipeline.json').read_text());changed['steps'][0]['outputs']=['changed.txt']
                (root/'pipeline.json').write_text(json.dumps(changed))
                page.close();stop(services[0])
                if args.preflight:fixture.write_text(json.dumps(plan['fixture']).replace('$SNAPSHOT',snapshot))
                out=(base/'daemon.stdout').open('wb');err=(base/'daemon.stderr').open('wb');files.extend([out,err])
                daemon=subprocess.Popen(common+['--daemon',str(queue)],stdout=out,stderr=err,env=env);services.append(daemon)
                url=start_web();deadline=started+plan['wall_seconds']
                token=api(url,'/api/auth/exchange',payload={'key':parse_qs(url.fragment)['hrns'][0]})['bearer']
                while time.monotonic()<deadline:
                    result=api(url,'/api/queue/result?id='+job,token=token)
                    if result.get('status') not in ['queued','running']:break
                    time.sleep(0.3)
                else:raise TimeoutError('registered wall budget exceeded')
                report['job_status']=result.get('status');checks['response_returned']=result.get('status')=='returned'
                rows=[row for row in api(url,'/api/fleet',token=token)['rows'] if row['specification_path']==snapshot]
                checks['two_children_completed']=len(rows)==2 and all(r['status']=='completed' for r in rows)
                checks['child_model_receipts']=len(rows)==2 and all(r['model']==plan['child_model'] and r['requests']>0 for r in rows)
                if rows:
                    pipeline=json.loads((root/rows[0]['report']).read_text());report['pipeline_status']=pipeline['status']
                    steps={step['id']:step for step in pipeline['steps']}
                    checks['sum_json']=json.loads((root/steps['sum']['manifest']['totals.json']['path']).read_text())==plan['expected_totals']
                    checks['render_text']=(root/steps['render']['manifest']['report.txt']['path']).read_text()==plan['expected_text']
                    report['step_usage']=[dict(id=r['step_id'],model=r['model'],requests=r['requests'],tokens=r['tokens']) for r in rows]
                page=browser.new_page();page.set_default_timeout(15000);page.goto(api(url,'/api/auth/link',token=token,payload={})['url'])
                page.get_by_role('button',name='Pipelines',exact=True).click()
                page.locator('#pipeline-load-path').fill(snapshot);page.get_by_role('button',name='Open',exact=True).click()
                expect(page.locator('#pipeline-path')).to_have_value(snapshot)
                expect(page.locator('#pipeline-report option')).to_have_count(2)
                page.locator('#pipeline-report').select_option(rows[0]['report'])
                expect(page.locator('#pipeline-nodes')).to_contain_text('completed')
                expect(page.locator('#pipeline-report-status')).to_contain_text('Matches saved file')
                checks['browser_result_graph']=True
                events=[json.loads(line) for line in (root/'.hrns'/str(result['session']+'.jsonl')).read_text().splitlines()]
                checks['no_confirmation_gate']=not any(row.get('type') in ['approval_needed','approval_required'] for row in events)
                checks['snapshot_unchanged']=json.loads((root/snapshot).read_text())==captured
                checks['inputs_unchanged']=(root/'invoices.csv').read_text()==plan['input']
                if not args.preflight:
                    receipts=list(base.glob('hrns-terminal-*/broker/budget.json'))
                    checks['one_automatic_broker']=len(receipts)==1
                    if len(receipts)==1:
                        budget=read_receipt(receipts[0]);report['usage']={k:budget[k] for k in ['requests','tokens','estimated']}
                        checks['registered_request_budget']=0<budget['requests']<=plan['worker_config']['max_requests']
                        checks['registered_model']=budget['policy']['model']==plan['parent_model']
                        checks['registered_admission_limits']=budget['policy']['max_requests']==plan['worker_config']['max_requests'] and budget['policy']['max_tokens']==plan['worker_config']['max_total_tokens']
                        counts={}
                        for path in receipts[0].parent.glob('request-*.json'):
                            model=read_receipt(path)['model'];counts[model]=counts.get(model,0)+1
                        report['requested_model_counts']=counts
                        checks['both_model_routes']=set(counts)=={plan['parent_model'],plan['child_model']} and sum(counts.values())==budget['requests']
                        checks['automatic_broker_stopped']=not (receipts[0].parent/'inference.sock').exists()
                checks['wall_budget']=time.monotonic()-started<=plan['wall_seconds']
                checks['config_unchanged']=json.loads(config.read_text())==plan['worker_config']
                checks['sources_unchanged']=all(digest(ROOT/path)==sha for path,sha in plan['source_sha256'].items())
                report.update(checks=checks,passed=all(checks.values()))
                report['status']='passed' if report['passed'] else 'failed'
            finally:browser.close()
    except Exception as error:
        report['error_type']=type(error).__name__
    finally:
        for proc in reversed(services):stop(proc)
        for proc in services:
            if proc.stdout is not None:proc.stdout.close()
        for stream in files:stream.close()
        report['wall_seconds']=round(time.monotonic()-started,3)
        output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':main()
