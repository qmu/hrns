"""Preregistered ordinary Full TUI: six measured builders, one queued pipeline.

Python owns the isolated evaluation world only. Product execution is Rust/Lua.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import tempfile
import time
from unittest import mock
from urllib.parse import quote

from native_cloud_generated import grade as grade_cloud, prepare as prepare_cloud
from native_generated_all import grade_all
from native_mountless_duckdb_grade import remote_database_verifier
from receipt_io import read_receipt
from run_native_pipeline import audited, grade, setup, stop_tui_owner
from run_native_tui_six_stage_report_open_live import await_result, events, expected_model_routes
from test_native_terminal import Terminal

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def replace_fixture(path, messages):
    staged = path.with_suffix('.next.json')
    staged.write_text(json.dumps(messages))
    staged.replace(path)


def validate_csv_contract(plan):
    csv_spec=next((item['specification'] for item in plan['trainings']
        if item['specification']['output_prefix']=='csv-training'),None)
    if csv_spec is None or 'CRLF line endings' not in csv_spec['objective']:
        raise RuntimeError('CSV objective must state the exact CRLF contract')
    outputs=csv_spec['cases'][0]['outputs']
    expected=next((item['expected'] for item in outputs if item['path']=='invoices.csv'),None)
    if not isinstance(expected,str) or '\r\n' not in expected or '\n' in expected.replace('\r\n',''):
        raise RuntimeError('CSV grader does not match the declared CRLF contract')


def durable_model_routes(specification, pipeline):
    expected = expected_model_routes(specification, pipeline)
    actual = []
    for step in pipeline['steps']:
        receipt = step.get('model_receipt') or {}
        routes = receipt.get('requested_models')
        if (receipt.get('requested_models_complete') is not True or
                not isinstance(routes, list) or
                len(routes) != receipt.get('requests') or
                not all(isinstance(route, str) for route in routes)):
            return False, actual
        actual.extend(routes)
    return actual == expected, actual


def durable_total_usage(rows, job):
    groups = []
    latest = None
    for row in rows:
        if row.get('type') == 'assistant':
            latest = row
        elif row.get('type') == 'done':
            if latest is None:
                return None
            groups.append(latest)
            latest = None
    if len(groups) != 2 or latest is not None:
        return None
    queue = job.get('usage') or {}
    measurements = [*groups, queue]
    if any(type(row.get('requests')) is not int or type(row.get('tokens')) is not int or
           row['requests'] <= 0 or row['tokens'] <= 0 or
           (row.get('estimated_total_tokens') if row is not queue else row.get('estimated')) is not False
           for row in measurements):
        return None
    if queue.get('usage_complete') is not True:
        return None
    return {'foreground':{'requests':groups[0]['requests'],'tokens':groups[0]['tokens']},
            'followup':{'requests':groups[1]['requests'],'tokens':groups[1]['tokens']},
            'queue':{'requests':queue['requests'],'tokens':queue['tokens']},
            'requests':sum(row['requests'] for row in measurements),
            'tokens':sum(row['tokens'] for row in measurements)}


def prepare_seed_without_bind(root, plan):
    """Build only frozen evaluator inputs with a hash-pinned host DuckDB CLI."""
    executable=Path(plan['grader_duckdb'])
    if digest(executable)!=plan['grader_duckdb_sha256']:
        raise RuntimeError('host grader DuckDB changed')
    for command in plan['seed_commands']:
        if len(command)!=4 or command[:3]!=['duckdb','training/invoices.duckdb','-c']:
            raise RuntimeError('unexpected seed command')
        result=subprocess.run([str(executable),*command[1:]],cwd=root,capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError('host evaluator seed command failed: '+result.stderr[:200].decode(errors='replace'))


def inspect_without_bind(path, rule, plan, root):
    """Read a bounded saved artifact with the independent host CLI."""
    executable=Path(plan['grader_duckdb'])
    if digest(executable)!=plan['grader_duckdb_sha256']:
        raise RuntimeError('host grader DuckDB changed')
    artifact=Path(path).resolve()
    if not artifact.is_relative_to(root.resolve()) or not artifact.is_file() or artifact.stat().st_size>16*1024*1024:
        raise RuntimeError('unexpected grader artifact')
    argv=rule['argv']
    if not argv or argv[0]!='duckdb' or len(argv)>7:
        raise RuntimeError('unexpected grader command')
    command=[str(executable),*(part.replace('/artifact',str(artifact)) for part in argv[1:])]
    result=subprocess.run(command,capture_output=True,timeout=rule.get('seconds',30))
    return result.returncode==0 and result.stdout==rule['expected_stdout'].encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, help='offline control only; no provider requests')
    parser.add_argument('--output', type=Path, help='required for offline control')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan['kind'] not in ('native_full_tui_six_generated_queued_v1',
                           'native_full_tui_six_generated_durable_v2') or plan['attempts'] != 1:
        parser.error('invalid plan')
    validate_csv_contract(plan)
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT/name) != expected:
            parser.error('frozen source changed: '+name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    if args.fixture:
        if args.output is None or args.output.resolve() == (ROOT/plan['evidence']).resolve():
            parser.error('offline control needs a distinct unused output')
        output = args.output
    else:
        if args.output is not None:
            parser.error('live result path is frozen in the plan')
        relative = args.plan.resolve().relative_to(ROOT)
        if subprocess.check_output(['git','show','@{upstream}:'+str(relative)],cwd=ROOT) != args.plan.read_bytes():
            parser.error('plan must match pushed upstream bytes')
        output = ROOT/plan['evidence']
    with output.open('x') as stream:
        json.dump({'status':'running','plan_sha256':digest(args.plan),'offline':bool(args.fixture)},stream)
    base = Path(tempfile.mkdtemp(prefix='hrns-tui-six-generated-',dir='/tmp')).resolve()
    base.chmod(0o700)
    result = {'kind':plan['kind'],'status':'failed','offline':bool(args.fixture),
              'plan_sha256':digest(args.plan),'protected_directory':str(base)}
    terminal = site = store = None
    owner_pid = None
    started = time.monotonic()
    try:
        root, site, store, values, urls = setup(base, {**plan,'seed_commands':[]})
        audited(site); audited(store)
        prepare_seed_without_bind(root,plan)
        result['cloud_setup'] = prepare_cloud(root,base,plan,urls)
        pinned = {name:digest(root/name) for name in ['pipeline.json','broker.lua',
            *plan['text_inputs'],*(item['path'] for item in plan['trainings']),
            *plan.get('binary_inputs',{}),*plan.get('seeded_inputs',[]),
            *plan.get('dynamic_inputs',[])]}
        home = base if args.fixture else Path.home()
        queue = home/'.hrns'/'queues'/hashlib.sha256(str(root.resolve()).encode()).hexdigest()
        config = {**plan['worker_config'],'secret_broker':str(base/'actions.json'),
                  'docker':{'program':plan['docker'],'images':[plan['image']],
                            'browser':plan['browser']}}
        config_path = base/'worker.json'
        config_path.write_text(json.dumps(config));config_path.chmod(0o600)
        fixture = None
        if args.fixture:
            messages = args.fixture.read_text()
            for key,url in urls.items():messages=messages.replace('{'+key+'}',url)
            if plan['kind'] == 'native_full_tui_six_generated_durable_v2':
                messages=messages.replace('tui-six-generated',plan['job_id'])
            fixture = base/'fixture.json';fixture.write_text(messages)
        terminal = Terminal(root,fixture,('--config',str(config_path),'--plugin',str(base/'cloud-prime.lua')),
            binary=plan['binary'],home=home,
            path=f"{Path.home()/'.cargo/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
        terminal.wait('hrns Full',seconds=15)
        processes = subprocess.check_output(['ps','-axo','pid=,command='],text=True,timeout=3)
        result['idle_parent_absent'] = not any(f'--daemon {queue}' in line and 'hrns' in line
            for line in processes.splitlines())
        if not result['idle_parent_absent']:
            raise RuntimeError('idle Full TUI unexpectedly started native parent')
        terminal.send('\x1b[200~'+plan['prompt']+'\x1b[201~\r')
        if fixture:
            scripted=json.loads(fixture.read_text())
            record=queue/'.hrns/queue.record'
            deadline=time.monotonic()+plan['wall_seconds']
            while time.monotonic()<deadline:
                failed_queue=next((row for row in events(root)
                    if row.get('type')=='tool_end' and row.get('name')=='queue_pipeline'
                    and row.get('is_error')),None)
                if failed_queue:
                    raise RuntimeError('scripted queue_pipeline failed: '+str(failed_queue.get('result'))[:300])
                if any(row.get('type')=='tool_start' and row.get('name')=='queue_pipeline'
                       for row in events(root)):
                    replace_fixture(fixture,scripted[plan['scripted_pipeline_children_start']:plan['scripted_followup_start']])
                    break
                if select.select([terminal.master],[],[],.01)[0]:
                    terminal.data+=os.read(terminal.master,65536)
            else:raise TimeoutError('scripted foreground did not call queue_pipeline')
            while time.monotonic()<deadline:
                if record.exists():
                    state=json.loads(record.read_text())
                    if any(row.get('id')==plan['job_id'] for row in state.get('jobs',[])):break
                if select.select([terminal.master],[],[],.01)[0]:
                    terminal.data+=os.read(terminal.master,65536)
            else:raise TimeoutError('scripted foreground did not queue pipeline')
            deadline=time.monotonic()+plan['wall_seconds']
            while time.monotonic()<deadline:
                state=json.loads(record.read_text())
                job=next(row for row in state['jobs'] if row.get('id')==plan['job_id'])
                if job['status'] in ('returned','failed','unknown','cancelled'):break
                if select.select([terminal.master],[],[],.1)[0]:
                    terminal.data+=os.read(terminal.master,65536)
            else:raise TimeoutError('scripted queued pipeline did not finish')
            scripted=json.loads(args.fixture.read_text())
            replace_fixture(fixture,scripted[plan['scripted_followup_start']:])
        if not fixture:
            deadline=time.monotonic()+plan['wall_seconds']
            while time.monotonic()<deadline:
                current=events(root)
                if any(row.get('type')=='tool_end' and row.get('name')=='queue_pipeline'
                    and row.get('is_error') for row in current):
                    raise RuntimeError('ordinary TUI queue_pipeline failed')
                if any(row.get('type')=='tool_start' and row.get('name')=='queue_pipeline'
                    for row in current):
                    break
                if any(row.get('type')=='done' for row in current):
                    raise RuntimeError('ordinary TUI stopped before queue_pipeline')
                if terminal.process.poll() is not None:
                    raise RuntimeError('ordinary TUI exited before queue_pipeline')
                if select.select([terminal.master],[],[],.1)[0]:
                    terminal.data+=os.read(terminal.master,65536)
            else:
                raise TimeoutError('no queue_pipeline call before wall bound')
        job, rows = await_result(terminal,root,queue,plan['job_id'],plan['wall_seconds'])
        owner_pid=job.get('owner_pid')
        result['job_status']=job['status']
        result['pipeline_outcome']=job.get('pipeline_outcome')
        result['pipeline_reports']=job.get('pipeline_reports',[])
        result['final_replies']=[row.get('text','')[:1500] for row in rows if row.get('type')=='done']
        result['tool_names']=[row.get('name') for row in rows if row.get('type')=='tool_start']
        result['automatic_followup']=any(row.get('type')=='user' and
            'Automatic hrns queue completion' in row.get('text','') for row in rows)
        terminal.send('/quit\r')
        result['terminal_exit']=terminal.finish()
        result['terminal_restored']=json.loads(terminal.restored.read_text()) is True
        session=job.get('session','missing')
        with mock.patch.object(subprocess,'run',side_effect=remote_database_verifier(
                subprocess.run,plan['docker'],plan['image'])) as verifier:
            checks,details,pipeline=grade(root,base,plan,site,store,session=session)
        result['grading_details']=details
        checks['mountless_database_verifier_used_once']=verifier.call_count==1
        with mock.patch('native_generated_all.inspect',side_effect=lambda path,rule,condition:
                inspect_without_bind(path,rule,condition,root)):
            checks['all_generated_candidates_scored_and_deployed'],result['trainings']=grade_all(root,plan,pipeline,store)
        observation_rule=plan['expected_observation']
        observations=result['trainings'].get('extract',{}).get('report',{}).get('input_observations',[])
        observed=next((row for row in observations if row.get('from')==observation_rule['from']
            and row.get('to')==observation_rule['to']),None)
        checks['declared_pdf_observed_before_generation']=bool(observed and len(observations)==1
            and observed.get('input_sha256')==digest(root/observation_rule['from'])
            and isinstance(observed.get('stdout'),str)
            and all(fragment in observed['stdout'] for fragment in observation_rule['contains'])
            and hashlib.sha256(observed['stdout'].encode()).hexdigest()==observed.get('stdout_sha256'))
        selected=[root/item['specification']['output_prefix']/f'main-{index}/best.lua'
            for index,item in enumerate(plan['trainings'],1)]
        checks['selected_sources_no_python_runtime']=all(path.is_file() and not re.search(
            rb'''["']python(?:3)?["']''',path.read_bytes(),re.IGNORECASE) for path in selected)
        checks['drive_ids_names_and_folders']=grade_cloud(root,plan,store)
        checks['typed_queue_completed']=job['status']=='returned' and job.get('pipeline_outcome')=='completed' and len(job.get('pipeline_reports',[]))==1
        checks['six_builders_then_one_queue']=result['tool_names'].count('build_harness')==6 and result['tool_names'].count('queue_pipeline')==1 and 'run_pipeline' not in result['tool_names']
        checks['automatic_truthful_followup']=result['automatic_followup'] and len(result['final_replies'])==2 and any(
            word in result['final_replies'][-1].lower() for word in ('completed','完了'))
        checks['ordinary_tui_restored']=result['terminal_exit']==0 and result['terminal_restored']
        checks['idle_parent_absent']=result['idle_parent_absent']
        checks['no_mandatory_approval_wait']=not any(row.get('type')=='approval_needed' for row in rows)
        checks['frozen_inputs_unchanged']=all(digest(root/name)==old for name,old in pinned.items())
        checks['per_step_requested_models']=(
            [step['deployment']['requested_model'] for step in pipeline['steps']]
            == [step['model'] for step in plan['specification']['steps']])
        upload_audit=[(method,path) for method,path in store.audit if
            (method=='PUT' and path=='/reports/2026-09.duckdb') or
            (method=='POST' and '/upload/drive/v3/files' in path)]
        result['upload_audit']=upload_audit
        # S3 training uses separate keys. At the queued key there must be one
        # PUT; Drive uses three PDFs in each training round plus five queued.
        checks['no_duplicate_remote_uploads']=(sum(method=='PUT' for method,_ in upload_audit)==1
            and sum(method=='POST' for method,_ in upload_audit)==11)
        sensitive=[*values.values(),*site.state['sessions'],(base/'certs/client.key').read_text()]
        sensitive += [quote(value,safe='') for value in sensitive]
        (base/'terminal.bytes').write_bytes(terminal.data)
        exposed=[path for path in root.rglob('*') if path.is_file()]+[base/'terminal.bytes']
        checks['no_secret_leak_in_retained_outputs']=not any(
            value.encode() in path.read_bytes() for path in exposed for value in sensitive)
        if plan['kind'] == 'native_full_tui_six_generated_durable_v2':
            checks['per_step_request_routes'],result['daemon_requested_models'] = durable_model_routes(plan['specification'],pipeline)
            result['durable_usage'] = durable_total_usage(rows,job)
            measured = result['durable_usage']
            result['total_requests'] = measured['requests'] if measured else None
            result['total_tokens'] = measured['tokens'] if measured else None
            checks['bounded_measured_usage'] = bool(measured and
                0 < measured['requests'] <= plan['max_total_requests'] and
                0 < measured['tokens'] <= plan['max_total_tokens'])
        else:
            receipts=sorted(base.glob('hrns-*/broker/budget.json'))
            result['usage']=[{key:read_receipt(path).get(key) for key in ('requests','tokens','estimated')}
                for path in receipts]
            result['total_requests']=sum(item['requests'] or 0 for item in result['usage'])
            result['total_tokens']=sum(item['tokens'] or 0 for item in result['usage'])
            try:
                daemon_broker=next(path.parent for path in receipts
                    if path.parent.parent.name.startswith(f'hrns-terminal-{owner_pid}-'))
                requested=[read_receipt(path)['model'] for path in sorted(
                    daemon_broker.glob('request-*.json'),key=lambda path:int(path.stem.split('-')[1]))]
                checks['per_step_request_routes']=requested==expected_model_routes(plan['specification'],pipeline)
                result['daemon_requested_models']=requested
            except (StopIteration,KeyError,TypeError,ValueError):
                checks['per_step_request_routes']=False
            checks['bounded_measured_usage']=(bool(result['usage']) and all(item['estimated'] is False
                for item in result['usage']) and 0<result['total_requests']<=plan['max_total_requests'] and
                0<result['total_tokens']<=plan['max_total_tokens'])
        result['checks']=checks
        if args.fixture:
            result['preflight_passed']=all(value for key,value in checks.items()
                if key not in ('per_step_request_routes','bounded_measured_usage'))
        result['passed']=all(checks.values())
        result['status']='completed'
    except Exception as error:
        result['error']=f'{type(error).__name__}: {error}'[:1500]
    finally:
        if owner_pid is not None:
            try:stop_tui_owner(plan['binary'],queue,owner_pid)
            except (OSError,RuntimeError,subprocess.SubprocessError) as error:
                result['owner_cleanup_error']=type(error).__name__;result['passed']=False
        if terminal is not None:
            terminal.close();(base/'terminal.bytes').write_bytes(terminal.data)
            if terminal.restored.exists():result['terminal_restored']=json.loads(terminal.restored.read_text()) is True
        for server in (site,store):
            if server is not None:server.shutdown();server.server_close()
        result['wall_seconds']=round(time.monotonic()-started,3)
        if result['wall_seconds']>plan['wall_seconds']:result['passed']=False
        output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'passed':result.get('passed',False),
        'checks':result.get('checks'),'error':result.get('error'),
        'requests':result.get('total_requests'),'tokens':result.get('total_tokens')}))


if __name__=='__main__':main()
