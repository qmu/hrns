"""One preregistered native six-step model integration; Python is evaluation only.

No legacy fleet, controller bridge or Python product broker. The protected run
contains synthetic secrets; publish only the scrubbed report, never that directory.
"""
import argparse
import csv
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import select
import signal
import subprocess
import tempfile
import threading
import time
from unittest import mock
from urllib.parse import quote

from mockworld import portal, storage
from native_mountless_duckdb_grade import remote_database_verifier
from test_native_secret_broker import certificates
from test_native_terminal import Terminal
from native_agent_queue_watch import observe, recorded_reports
from native_agent_revision_grade import grade_recorded_revision
from receipt_io import read_receipt, list_receipt_names
from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ['number', 'date', 'customer', 'net', 'tax', 'total']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stop(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)


def stop_tui_owner(binary, queue, pid):
    command = subprocess.check_output(['ps', '-p', str(pid), '-o', 'command='], text=True).strip()
    if not command.startswith(f'{binary} --daemon {queue} '):
        raise RuntimeError('TUI-started queue owner identity changed')
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with (queue / '.hrns/daemon.lock').open('rb') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                pass
        time.sleep(.05)
    raise RuntimeError('TUI-started queue owner did not release its lock')


def run_tui_job(base, root, queue, plan, fixture, lazy=False, agent=False):
    tui = None
    owner_pid = None
    topology = None
    docker_topology = None
    try:
        def drain():
            if select.select([tui.master],[],[],.05)[0]:
                tui.data+=os.read(tui.master,65536)

        options = ('--config', str(base/'worker.json')) if lazy else (
            '--queue', str(queue), '--config', str(base/'worker.json'))
        if 'cloud_generation' in plan:
            options += ('--plugin', str(base/'cloud-prime.lua'))
        tui = Terminal(root, fixture, options, binary=plan['binary'],
                       home=base if fixture is not None else Path.home())
        tui.wait('hrns Full')
        if plan.get('host_topology'):
            from native_full_topology import HostTopologyObserver
            topology = HostTopologyObserver(tui, queue, plan['binary'])
            topology.start()
        if plan.get('docker_topology'):
            from native_full_topology import DockerTopologyObserver
            docker_topology = DockerTopologyObserver(root, plan['docker'])
            docker_topology.start()
        if not lazy:
            tui.wait('常時稼働親を起動し')
        if agent:
            tui.send('\x1b[200~'+plan['agent_prompt']+'\x1b[201~\r')
            start_deadline=time.monotonic()+60
            while not (root/'.hrns/main.jsonl').exists():
                if time.monotonic()>=start_deadline:
                    raise TimeoutError('foreground TUI turn did not start: '+tui.data[-1000:].decode(errors='replace'))
                if tui.process.poll() is not None:
                    raise RuntimeError('Full TUI exited before foreground turn started')
                drain()
        else:
            tui.send('\x1b[200~/queue --id repair '+plan['prompt']+'\x1b[201~\r')
            tui.wait('ジョブ repair を投入しました')
        if agent:
            observed=observe(queue/'.hrns/queue.record',root/'.hrns/main.jsonl',drain,
                             lambda:tui.process.poll() is None,wall_timeout=plan['wall_seconds'])
            state={'jobs':observed['jobs']}
            events=observed['events']
            job=state['jobs'][-1]
            recorded={field:[{'job_id':row['job_id'],'session':row['session'],
                              'path':row['path'],'status':row['report'].get('status')}
                             for row in recorded_reports(root,state['jobs'],field)]
                      for field in ('pipeline_reports','harness_reports')}
        else:
            deadline = time.monotonic()+plan['wall_seconds']
            while time.monotonic()<deadline:
                record=queue/'.hrns/queue.record'
                if not record.exists():
                    if tui.process.poll() is not None:
                        raise RuntimeError('Full TUI exited before a queued job was submitted')
                    drain()
                    continue
                state=json.loads(record.read_text())
                if state['jobs']:
                    owner_pid=state['jobs'][0].get('owner_pid')
                if state['jobs'] and state['jobs'][0]['status'] in ('returned','failed','unknown'):
                    break
                if tui.process.poll() is not None:
                    raise RuntimeError('Full TUI exited before the queued job completed')
                drain()
            else:
                raise TimeoutError('Full TUI queued job exceeded registered wall limit: '+tui.data[-1000:].decode(errors='replace'))
            job=state['jobs'][0]
        owner_pid=job.get('owner_pid')
        mark=len(tui.data)
        tui.send('/jobs\r');tui.wait(job['id']+'  ·  '+job['status'],mark)
        mark=len(tui.data)
        tui.send('\r');tui.wait('状態: '+job['status'],mark)
        mark=len(tui.data)
        tui.send('\x1b');tui.wait('常時稼働ジョブ',mark)
        mark=len(tui.data)
        tui.send('\x1b');tui.wait('MESSAGE',mark)
        tui.send('/quit\r')
        exit_code=tui.finish()
        restored=json.loads(tui.restored.read_text())
        stop_tui_owner(plan['binary'],queue,owner_pid)
        owner_pid=None
        host_topology=topology.finish() if topology else None
        docker_topology_result=docker_topology.finish() if docker_topology else None
        expected_jobs=2 if plan.get('repair_api') in ('run_pipeline_with_repair','queue_repair_chain') else 1
        return {'queue_jobs':state['jobs'],'queue_job':job,'worker_exit':exit_code,
                'tui':{'terminal_restored':restored,'queued_once':len(state['jobs'])==expected_jobs,
                       'status_reviewed':True,'automatic_parent':True},
                'foreground_events':events if agent else None,
                'recorded_reports':recorded if agent else None,
                'host_topology':host_topology,'docker_topology':docker_topology_result}
    finally:
        if topology is not None:
            topology.finish()
        if docker_topology is not None:
            docker_topology.finish()
        if tui is not None:
            (base/'worker.stdout').write_bytes(tui.data)
            (base/'worker.stderr').write_bytes(b'')
            tui.close()
        if owner_pid is not None:
            try:
                stop_tui_owner(plan['binary'],queue,owner_pid)
            except (OSError,RuntimeError,subprocess.SubprocessError):
                pass


def audited(server):
    original = server.RequestHandlerClass
    server.audit = []
    class Handler(original):
        def do_GET(self):
            self.server.audit.append(['GET', self.path])
            super().do_GET()
        def do_POST(self):
            self.server.audit.append(['POST', self.path])
            super().do_POST()
        def do_PUT(self):
            self.server.audit.append(['PUT', self.path])
            super().do_PUT()
    server.RequestHandlerClass = Handler
    threading.Thread(target=server.serve_forever, daemon=True).start()


def setup(base, plan):
    root, certs = base / 'workspace', base / 'certs'
    root.mkdir(mode=0o700)
    certs.mkdir(mode=0o700)
    certificates(certs)
    values = {name: 'CANARY-native-' + name + '-' + secrets.token_hex(12) for name in ['user', 'pw', 's3', 'drive']}
    if plan.get('cloud_protocol'):
        values.update(access='AKIA' + secrets.token_hex(8).upper(),
            session='CANARY-cloud-session-' + secrets.token_hex(12),
            client='CANARY-cloud-client-' + secrets.token_hex(12),
            client_secret='CANARY-cloud-client-secret-' + secrets.token_hex(12))
    for name, value in values.items():
        (base / name).write_text(value)
        (base / name).chmod(0o600)
    site = portal.serve(0, values['user'], values['pw'], plan['faults'], certs=certs)
    if plan.get('cloud_protocol'):
        from mockworld import cloud_storage
        store = cloud_storage.serve(0, dict(access=values['access'], secret=values['s3'], session=values['session'],
            region='ap-northeast-1', client=values['client'], client_secret=values['client_secret'], refresh=values['drive']), certs)
    else:
        store = storage.serve(0, values['s3'], values['drive'], tls_certs=certs)
    urls = {'portal': f'https://127.0.0.1:{site.server_port}', 'storage': f'https://127.0.0.1:{store.server_port}'}
    policy = {'version': 1, 'secrets': {n: {'file': str(base / n)} for n in values}, 'actions': {}}
    policy['secrets']['cert'] = {'file': str(certs / 'client-bundle.pem'), 'kind': 'client_cert'}
    policy['actions']['portal'] = {'description': 'Invoice certificate portal', 'origins': [urls['portal']],
        'secrets': ['user', 'pw', 'cert'], 'client_cert': 'cert', 'ca': str(certs / 'ca.pem'),
        'login': {'url': urls['portal'] + '/login', 'method': 'POST', 'form': {'user': '{{user}}', 'password': '{{pw}}'}}}
    for name in ['s3', 'drive']:
        policy['actions'][name] = {'origins': [urls['storage']], 'secrets': [name], 'ca': str(certs / 'ca.pem')}
    if plan.get('cloud_protocol'):
        policy['actions']['s3'].update(secrets=[], s3=dict(region='ap-northeast-1', access_key='access', secret_key='s3', session_token='session'))
        policy['actions']['drive'].update(secrets=[], oauth=dict(token_url=urls['storage'] + '/token',
            client_id='client', client_secret='client_secret', refresh_token='drive'))
    (base / 'actions.json').write_text(json.dumps(policy))
    (base / 'actions.json').chmod(0o600)
    specification = json.dumps(plan['specification'])
    for key, url in urls.items():
        specification = specification.replace('{' + key + '}', url)
    (root / 'pipeline.json').write_text(specification)
    (root / 'broker.lua').write_bytes((ROOT / 'recipes/broker_http.lua').read_bytes())
    if 'training' in plan:
        training = json.dumps(plan['training'])
        for key, url in urls.items():
            training = training.replace('{' + key + '}', url)
        (root / 'training.json').write_text(training)
        for case in plan['training']['cases']:
            for item in case['inputs']:
                target = root / item['from']
                target.parent.mkdir(parents=True, exist_ok=True)
                if item['from'] not in plan.get('text_inputs', {}):
                    target.write_bytes((ROOT / 'eval/mockworld/pdfs' / target.name).read_bytes())
    for name, content in plan.get('text_inputs', {}).items():
        for key, url in urls.items():
            content = content.replace('{' + key + '}', url)
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    if 'trainings' in plan:
        from native_generated_all import prepare
        prepare(root,plan,urls)
    return root, site, store, values, urls


def grade(root, base, plan, site, store, session='main', recorded_pair=None):
    expected = [{f: r[f] for f in FIELDS} for r in json.loads((ROOT / 'eval/mockworld/invoices.json').read_text())
                if r['date'].startswith(plan['period'])]
    expected.sort(key=lambda r: r['number'])
    names = [r['number'] for r in expected]
    checks, details = {}, {}
    run = f"runs/invoices-{session}-{plan.get('pipeline_sequence', 1)}"
    report_path = root / run / 'report.json'
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    step_runs = {}
    if recorded_pair is not None:
        initial, suffix = recorded_pair
        original_ids = [step['id'] for step in plan['specification']['steps']]
        if (initial.get('status') != 'partial' or initial.get('stopped_at') != 'extract'
            or [step.get('id') for step in initial.get('steps', [])] != original_ids
            or [step.get('status') for step in initial['steps']] !=
                ['completed', 'partial', 'pending', 'pending', 'pending', 'pending']
            or suffix.get('status') != 'completed'
            or [step.get('id') for step in suffix.get('steps', [])] != original_ids[1:]
            or any(step.get('status') != 'completed' for step in suffix['steps'])):
            raise ValueError('recorded repair reports do not form a completed six-stage sequence')
        step_runs = {original_ids[0]: initial['run'],
                     **{step['id']: suffix['run'] for step in suffix['steps']}}
        report = {'status': 'completed', 'steps': [initial['steps'][0], *suffix['steps']],
                  'run': suffix['run'], 'source_run': initial['run']}
    checks['six_steps_completed'] = report.get('status') == 'completed' and [s.get('status') for s in report.get('steps', [])] == ['completed'] * 6
    by_id = {s['id']: s for s in report.get('steps', [])}
    def artifact(step, name):
        receipt = by_id[step]['manifest'][name]
        specification = next(s for s in plan['specification']['steps'] if s['id'] == step)
        expected_path = f"{step_runs.get(step,run)}/{step}/output-{specification['outputs'].index(name) + 1}"
        path = root / expected_path
        if receipt['path'] != expected_path:
            raise ValueError('unexpected artifact receipt path')
        if not path.resolve().is_relative_to(root):
            raise ValueError('artifact escapes workspace')
        if path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError('artifact exceeds size limit')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != receipt['sha256']:
            raise ValueError('artifact digest mismatch')
        return data
    def check(name, fn):
        try:
            checks[name] = bool(fn())
        except Exception as error:
            checks[name] = False
            details[name] = type(error).__name__
    def json_grade():
        rows = [json.loads(artifact('extract', f'json/{n}.json')) for n in names]
        return rows == expected and all(type(row[f]) is int for row in rows for f in ['net', 'tax', 'total'])
    check('json_exact_schema_and_values', json_grade)
    def csv_grade():
        reader = csv.DictReader(io.StringIO(artifact('csv', 'invoices.csv').decode()))
        return reader.fieldnames == FIELDS and list(reader) == [{k: str(v) for k, v in r.items()} for r in expected]
    check('csv_exact_rows', csv_grade)
    def database_grade():
        data = store.state['s3']['reports/2026-09.duckdb']
        if data != artifact('database', 'invoices.duckdb'):
            return False
        path = base / 'remote.duckdb'
        path.write_bytes(data)
        native = plan.get('native_database_verifier', False)
        code = "import duckdb,json; c=duckdb.connect('/remote.duckdb',read_only=True); print(json.dumps(c.execute('select number,cast(date as varchar),customer,net,tax,total from invoices order by number').fetchall()))"
        query = (["duckdb", "-csv", "-noheader", "-readonly", "/remote.duckdb",
            "select number,cast(date as varchar),customer,net,tax,total from invoices order by number"] if native
            else ['python', '-c', code])
        result = subprocess.run([plan['docker'], 'run', '--rm', '--network=none', '--read-only', '--cap-drop=ALL',
            '--security-opt=no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
            '--mount', f'type=bind,src={path},dst=/remote.duckdb,readonly', plan['image'], *query],
            capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError('independent database query failed')
        rows = ([[number, date, customer, int(net), int(tax), int(total)]
                 for number, date, customer, net, tax, total in csv.reader(io.StringIO(result.stdout.decode()))]
                if native else json.loads(result.stdout))
        return rows == [[r[f] for f in FIELDS] for r in expected]
    check('remote_database_exact_rows', database_grade)
    def pdf_grade():
        saved = store.state['drive']['invoices']
        return sorted(saved) == [n + '.pdf' for n in names] and all(
            saved[n + '.pdf'] == artifact('download', f'pdfs/{n}.pdf') == (ROOT / 'eval/mockworld/pdfs' / (n + '.pdf')).read_bytes() for n in names)
    check('all_remote_pdfs_exact_bytes', pdf_grade)
    checks['portal_form_used'] = ['POST', '/login'] in site.audit and ['GET', '/reports'] in site.audit and ['POST', '/reports'] in site.audit
    return checks, details, report


def grade_training(root, plan, pipeline):
    """Recompute training scores from actual artifacts, not the builder's assertion."""
    spec = plan['training']
    run = root / spec['output_prefix'] / 'main-1'
    report = json.loads((run / 'report.json').read_text())
    rows = report['rounds']
    valid = len(rows) == spec['rounds'] and report['status'] == 'finished'
    if 'expected_observation' in plan:
        expected = plan['expected_observation']
        observations = report.get('input_observations', [])
        matching = [item for item in observations if item.get('from') == expected['from']
                    and item.get('to') == expected['to']]
        valid &= len(observations) == len(spec.get('input_observations', [])) == 1 and len(matching) == 1
        if matching:
            observation = matching[0]
            stdout = observation.get('stdout')
            valid &= (isinstance(stdout, str) and len(stdout.encode()) <= 4096
                      and all(fragment in stdout for fragment in expected['contains'])
                      and observation.get('input_sha256') == digest(root / expected['from'])
                      and observation.get('stdout_sha256') == hashlib.sha256(stdout.encode()).hexdigest())
    scores = []
    for index, row in enumerate(rows, 1):
        score = 0
        for number, case in enumerate(spec['cases'], 1):
            trial = next((t for t in row.get('cases', []) if t['index'] == number), {})
            passed = trial.get('child_status') == 'completed' and trial.get('artifacts_complete') is True
            for n, output in enumerate(case['outputs'], 1):
                path = run / f'round-{index}/case-{number}/output-{n}'
                passed &= path.is_file() and (digest(path) == output['expected_sha256']
                    if 'expected_sha256' in output else path.read_bytes() == output['expected'].encode())
            score += int(passed)
        valid &= row['passed'] == score
        scores.append(score)
    best = scores.index(max(scores)) + 1
    source = run / f'round-{best}/candidate.lua'
    selected = run / 'best.lua'
    valid &= max(scores) == len(spec['cases']) and report['accepted'] is True and report['best']['round'] == best
    valid &= source.read_bytes() == selected.read_bytes()
    if plan.get('native_generated_no_python'):
        valid &= b'python' not in selected.read_bytes().lower()
    extraction = next(s for s in pipeline['steps'] if s['id'] == plan.get('generated_step', 'extract'))
    plugins = extraction['deployment']['plugins']
    valid &= len(plugins) == 1 and plugins[0]['sha256'] == digest(selected)
    return bool(valid), report


def replay_browser(root, base, plan):
    """Fixed tool invocation of retained browser Lua on the held-out period."""
    replay = base / 'browser-replay'
    replay.mkdir()
    source = root / plan['training']['output_prefix'] / 'main-1/best.lua'
    (replay / 'candidate.lua').write_bytes(source.read_bytes())
    (replay / 'job.json').write_bytes((root / 'download-job.json').read_bytes())
    expected = [r['number'] for r in json.loads((ROOT / 'eval/mockworld/invoices.json').read_text())
                if r['date'].startswith(plan['period'])]
    specification = dict(id='browser', output_prefix='runs', steps=[dict(id='download',
        objective='Call acquire_invoices once, inspect results, then finish truthfully.',
        preset='minimum', image=plan['image'], plugins=['candidate.lua'],
        inputs=[{'from': 'job.json', 'to': 'job.json'}], outputs=['pdfs/'+n+'.pdf' for n in expected])])
    (replay / 'pipeline.json').write_text(json.dumps(specification))
    config = dict(secret_broker=str(base/'actions.json'),
        docker=dict(program=plan['docker'], images=[plan['image']], browser=plan['browser']),
        max_requests=4, max_subagents=1, command_timeout_secs=60)
    (base/'replay-config.json').write_text(json.dumps(config))
    (base/'replay-fixture.json').write_text(json.dumps([call('run_pipeline', {'specification':'pipeline.json'}),
        call('acquire_invoices', {}), finish(), {'role':'assistant','content':'Replay returned.'}]))
    try:
        result = subprocess.run([plan['binary'],'--preset','full','--root',str(replay),
            '--config',str(base/'replay-config.json'),'--fixture',str(base/'replay-fixture.json'),
            '-p','Execute the prepared replay once.'],capture_output=True,
            env={'PATH':'','HOME':str(base)},timeout=plan['replay_wall_seconds'])
    finally:
        (base/'replay-cleanup.json').write_text('[]')
        cleanup = subprocess.run([plan['binary'],'--preset','full','--root',str(replay),
            '--config',str(base/'replay-config.json'),'--no-exec','--fixture',str(base/'replay-cleanup.json'),
            '--list-tools'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=60)
        if cleanup.returncode:
            raise RuntimeError('browser replay cleanup failed')
    run = replay/'runs/browser-main-1'
    report = json.loads((run/'report.json').read_text())
    checks = [((run/f'download/output-{i}').read_bytes() ==
        (ROOT/'eval/mockworld/pdfs'/f'{name}.pdf').read_bytes()) for i,name in enumerate(expected,1)]
    return (result.returncode == 0 and report['status'] == 'completed' and all(checks)), dict(
        worker_exit=result.returncode, pipeline=report, exact_pdf_checks=checks,
        source_sha256=digest(source), no_model_inference=True, no_source_revision=True)


def replay_generated_csv(root, base, plan):
    """Run the retained generated CSV tool against separate JSON inputs once."""
    replay = base / 'csv-replay'
    replay.mkdir()
    expected = [{f: row[f] for f in FIELDS} for row in json.loads((ROOT / 'eval/mockworld/invoices.json').read_text())
                if row['date'].startswith(plan['period'])]
    expected.sort(key=lambda row: row['number'])
    (replay / 'json').mkdir()
    for row in expected:
        (replay / 'json' / (row['number'] + '.json')).write_text(json.dumps(row))
    source = root / plan['training']['output_prefix'] / 'main-1/best.lua'
    (replay / 'candidate.lua').write_bytes(source.read_bytes())
    spec = {'id': 'csv', 'output_prefix': 'heldout', 'steps': [{
        'id': 'csv', 'objective': 'Call bundle_csv once, inspect the result, then finish.',
        'preset': 'minimum', 'image': plan['image'], 'plugins': ['candidate.lua'],
        'inputs': [{'from': 'json/' + row['number'] + '.json', 'to': 'json/' + row['number'] + '.json'}
                   for row in expected], 'outputs': ['invoices.csv']}]}
    (replay / 'pipeline.json').write_text(json.dumps(spec))
    config = {'docker': {'program': plan['docker'], 'images': [plan['image']]},
              'max_requests': 4, 'max_subagents': 1, 'command_timeout_secs': 30}
    (base / 'csv-replay-config.json').write_text(json.dumps(config))
    (base / 'csv-replay-fixture.json').write_text(json.dumps([
        call('run_pipeline', {'specification': 'pipeline.json'}), call('bundle_csv', {}), finish(),
        {'role': 'assistant', 'content': 'Replay returned.'}]))
    try:
        result = subprocess.run([plan['binary'], '--preset', 'full', '--root', str(replay),
            '--config', str(base / 'csv-replay-config.json'), '--fixture', str(base / 'csv-replay-fixture.json'),
            '-p', 'Run retained CSV tool once.'], capture_output=True,
            env={'PATH': '', 'HOME': str(base)}, timeout=plan['replay_wall_seconds'])
    finally:
        (base / 'csv-replay-cleanup.json').write_text('[]')
        cleanup = subprocess.run([plan['binary'], '--preset', 'full', '--root', str(replay),
            '--config', str(base / 'csv-replay-config.json'), '--no-exec',
            '--fixture', str(base / 'csv-replay-cleanup.json'), '--list-tools'],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
        if cleanup.returncode:
            raise RuntimeError('CSV replay cleanup failed')
    report = json.loads((replay / 'heldout/csv-main-1/report.json').read_text())
    artifact = replay / report['steps'][0]['manifest']['invoices.csv']['path']
    rows = csv.DictReader(io.StringIO(artifact.read_text()))
    passed = result.returncode == 0 and report['status'] == 'completed'
    passed &= rows.fieldnames == FIELDS and list(rows) == [{key: str(row[key]) for key in FIELDS}
                                                       for row in expected]
    return bool(passed), {'worker_exit': result.returncode, 'pipeline': report,
                          'source_sha256': digest(source), 'no_model_inference': True,
                          'no_source_revision': True}


def replay_generated(root, base, plan):
    """Invoke the generated tool on held-out PDFs with scripted calls, no repair/model."""
    if plan.get('generated_step') == 'download':
        return replay_browser(root, base, plan)
    if plan.get('generated_step') == 'csv':
        return replay_generated_csv(root, base, plan)
    replay = base / 'replay-workspace'
    replay.mkdir()
    expected = [{f: r[f] for f in FIELDS} for r in json.loads((ROOT / 'eval/mockworld/invoices.json').read_text())
                if r['date'].startswith(plan['period'])]
    (replay / 'pdfs').mkdir()
    for row in expected:
        name = row['number'] + '.pdf'
        (replay / 'pdfs' / name).write_bytes((ROOT / 'eval/mockworld/pdfs' / name).read_bytes())
    (replay / 'candidate.lua').write_bytes((root / plan['training']['output_prefix'] / 'main-1/best.lua').read_bytes())
    generated_image = plan.get('generated_image', plan['image'])
    spec = {'id': 'extract', 'output_prefix': 'heldout', 'steps': [{
        'id': 'extract', 'objective': 'Call extract_invoices once, inspect its result, then finish.',
        'preset': 'minimum', 'image': generated_image, 'plugins': ['candidate.lua'],
        'inputs': [{'from': 'pdfs/' + r['number'] + '.pdf', 'to': 'pdfs/' + r['number'] + '.pdf'} for r in expected],
        'outputs': ['json/' + r['number'] + '.json' for r in expected]}]}
    (replay / 'pipeline.json').write_text(json.dumps(spec))
    config = {'docker': {'program': plan['docker'], 'images': [plan['image'], *plan.get('additional_images', [])]},
              'max_requests': 4, 'max_subagents': 1, 'command_timeout_secs': 30}
    (base / 'replay-config.json').write_text(json.dumps(config))
    (base / 'replay-fixture.json').write_text(json.dumps([
        call('run_pipeline', {'specification': 'pipeline.json'}), call('extract_invoices', {}), finish(),
        {'role': 'assistant', 'content': 'Replay returned.'}]))
    try:
        result = subprocess.run([plan['binary'], '--preset', 'full', '--root', str(replay),
            '--config', str(base / 'replay-config.json'), '--fixture', str(base / 'replay-fixture.json'),
            '-p', 'Run the prepared replay pipeline once.'], capture_output=True,
            env={'PATH': '', 'HOME': str(base)}, timeout=plan['replay_wall_seconds'])
    finally:
        (base / 'replay-cleanup.json').write_text('[]')
        cleanup = subprocess.run([plan['binary'], '--preset', 'full', '--root', str(replay),
            '--config', str(base / 'replay-config.json'), '--no-exec', '--fixture', str(base / 'replay-cleanup.json'),
            '--list-tools'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
        if cleanup.returncode:
            raise RuntimeError('generated replay cleanup failed')
    report = json.loads((replay / 'heldout/extract-main-1/report.json').read_text())
    actual = [json.loads((replay / f'heldout/extract-main-1/extract/output-{n}').read_text())
              for n in range(1, len(expected) + 1)]
    passed = result.returncode == 0 and report['status'] == 'completed' and actual == expected
    passed &= all(type(r[f]) is int for r in actual for f in ['net', 'tax', 'total'])
    return bool(passed), {'worker_exit': result.returncode, 'pipeline': report, 'no_model_inference': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, help='offline control only; replaces URL markers before execution')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    recovery_mode=plan.get('entrypoint')=='daemon_builder_recovery'
    agent_tui=plan.get('entrypoint')=='tui_daemon_agent'
    dynamic_agent=agent_tui and plan.get('agent_revision_dynamic') is True
    tui_mode=plan.get('entrypoint') in ('tui_daemon','tui_daemon_lazy','tui_daemon_agent')
    lazy_tui=plan.get('entrypoint') in ('tui_daemon_lazy','tui_daemon_agent')
    daemon_mode = plan.get('entrypoint') in ('daemon','daemon_builder_recovery','tui_daemon','tui_daemon_lazy','tui_daemon_agent')
    if plan.get('entrypoint', 'oneshot') not in ('daemon', 'daemon_builder_recovery', 'tui_daemon', 'tui_daemon_lazy','tui_daemon_agent', 'oneshot') or (daemon_mode and 'runtime_revision' not in plan):
        parser.error('unsupported pipeline entrypoint/condition')
    for name, expected in plan['source_sha256'].items():
        if digest(ROOT / name) != expected:
            parser.error('frozen source changed: ' + name)
    if digest(plan['binary']) != plan['binary_sha256']:
        parser.error('frozen binary changed')
    if not args.fixture:
        relative = args.plan.resolve().relative_to(ROOT)
        registered = subprocess.check_output(['git', 'show', '@{upstream}:' + str(relative)], cwd=ROOT)
        if registered != args.plan.read_bytes() or args.output.resolve() != (ROOT / plan['evidence']).resolve():
            parser.error('live plan must match upstream and use its registered output')
    elif args.output.resolve() == (ROOT / plan['evidence']).resolve():
        parser.error('offline controls must use a separate report')
    # Durable one-attempt marker before any potential inference.
    with args.output.open('x') as stream:
        json.dump({'status': 'running', 'plan_sha256': digest(args.plan), 'offline': bool(args.fixture)}, stream)
    base = Path(tempfile.mkdtemp(prefix='h-np-', dir='/tmp')).resolve()
    base.chmod(0o700)
    session = 'main'
    if daemon_mode:
        queue = ((base if args.fixture else Path.home())/'.hrns'/'queues'/
                 hashlib.sha256(str((base/'workspace').resolve()).encode()).hexdigest()) if lazy_tui else base/'queue'
        session = 'queue-' + hashlib.sha256((str(queue)+'\0repair').encode()).hexdigest()[:32]
        # Resolve before setup/inference. Never change expectations from results.
        if not dynamic_agent:
            plan = json.loads(json.dumps(plan).replace('main-1',session+'-1')
                              .replace('main-2',session+'-2').replace('main-3',session+'-3'))
    result = {'kind': 'native_six_step_integration', 'plan_sha256': digest(args.plan), 'offline': bool(args.fixture),
              'protected_directory': str(base), 'limitations': plan['limitations']}
    worker = broker = site = store = checkpoint = None
    broker_run = base / 'broker'
    values = {}
    started = time.monotonic()
    try:
        root, site, store, values, urls = setup(base, plan)
        audited(site)
        audited(store)
        if 'cloud_generation' in plan:
            from native_cloud_generated import prepare as prepare_cloud
            result['cloud_setup']=prepare_cloud(root,base,plan,urls)
        if recovery_mode:
            from native_owner_checkpoint import NativeOwnerCheckpoint
            checkpoint=NativeOwnerCheckpoint(base,base/'actions.json',base/'certs')
        frozen_spec, frozen_plugin = digest(root / 'pipeline.json'), digest(root / 'broker.lua')
        frozen_failure = digest(root / 'failure.json') if dynamic_agent else None
        frozen_training = digest(root / 'training.json') if 'training' in plan else None
        frozen_text = {name: digest(root/name) for name in plan.get('text_inputs', {})}
        frozen_many = {item['path']:digest(root/item['path']) for item in plan.get('trainings',[])}
        frozen_many.update({name:digest(root/name) for name in plan.get('binary_inputs',{})})
        frozen_many.update({name:digest(root/name) for name in plan.get('seeded_inputs',[])})
        frozen_many.update({name:digest(root/name) for name in plan.get('dynamic_inputs',[])})
        config = {**plan['worker_config'], 'secret_broker': str(base / 'actions.json'),
                  'docker': {'program': plan['docker'], 'images': [plan['image'], *plan.get('additional_images', [])]}}
        if 'browser' in plan:
            config['docker']['browser'] = plan['browser']
        command = [plan['binary'], '--preset', 'full', '--root', str(root), '--config', str(base / 'worker.json')]
        command += ['--daemon', str(queue)] if daemon_mode else ['--json', '-p']
        if 'cloud_generation' in plan:
            command += ['--plugin',str(base/'cloud-prime.lua')]
        if checkpoint:command += ['--plugin',str(checkpoint.plugin)]
        env = {'PATH': '', 'HOME': str(base)}
        if args.fixture:
            fixture = args.fixture.read_text()
            for key, url in urls.items():
                fixture = fixture.replace('{' + key + '}', url)
            if recovery_mode:
                messages=json.loads(fixture)
                runs=[i for i,m in enumerate(messages) if any(t.get('function',{}).get('name')=='run_pipeline' for t in m.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]))]
                if len(runs)!=2:raise ValueError('recovery fixture requires the two original pipeline calls')
                del messages[runs[1]]
                fixture=json.dumps(messages)
            (base / 'fixture.json').write_text(fixture)
            command += ['--fixture', str(base / 'fixture.json')]
        elif not tui_mode:
            run = base / 'broker'
            errors = (base / 'broker.stderr').open('wb')
            try:
                broker = subprocess.Popen([plan['binary'], 'control', 'serve', '--run-dir', str(run),
                    '--parent-pid', str(os.getpid()), '--model', plan['worker_config']['model'],
                    '--models', json.dumps(plan['worker_config']['elastic']['models']), '--effort', 'low', '--verbosity', 'low',
                    '--max-requests', str(plan['worker_config']['max_requests']), '--max-tokens', str(plan['worker_config']['max_total_tokens']),
                    '--timeout', '120'], stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True)
            finally:
                errors.close()
            until = time.monotonic() + 10
            while not (run / 'inference.sock').exists():
                if broker.poll() is not None or time.monotonic() >= until:
                    raise RuntimeError('native inference broker unavailable')
                time.sleep(.05)
            config['broker_socket'] = str(run / 'inference.sock')
        (base / 'worker.json').write_text(json.dumps(config))
        (base / 'worker.json').chmod(0o600)
        if daemon_mode and not tui_mode:
            (base/'job.json').write_text(json.dumps({'id':'repair','prompt':plan['prompt']}))
            queued = subprocess.run([plan['binary'],'queue',str(queue),'enqueue',str(base/'job.json')],
                                    env=env,capture_output=True,timeout=10)
            if queued.returncode:
                raise RuntimeError('native enqueue failed')
        if tui_mode:
            result.update(run_tui_job(base, root, queue, plan,
                                      base/'fixture.json' if args.fixture else None,lazy=lazy_tui,agent=agent_tui))
            if not args.fixture and not lazy_tui:
                runs=list(base.glob('hrns-terminal-*/broker/budget.json'))
                if len(runs)!=1:
                    raise RuntimeError('expected exactly one automatic native broker')
                broker_run=runs[0].parent
            if result['queue_job']['status']!='returned':
                raise RuntimeError('queued job did not return: '+str(result['queue_job'].get('error',
                                   result['queue_job'].get('reason','unknown outcome')))[:300])
            if plan.get('host_topology'):
                observed=result['host_topology']
                result['host_topology_passed']=(observed['samples']>=20
                    and not observed['sample_errors']
                    and all(role in observed['observed_roles'] for role in
                            ('tui','native_queue_parent','native_inference_broker','foreground_worker')))
            if plan.get('docker_topology'):
                observed=result['docker_topology']
                result['docker_topology_passed']=(observed['samples']>=1
                    and not observed['sample_errors'] and observed['peak_memory_kib']>0)
        else:
            with (base / 'worker.stdout').open('wb') as stdout, (base / 'worker.stderr').open('wb') as stderr:
                invocation = command if daemon_mode else [*command, '--', plan['prompt']]
                worker = subprocess.Popen(invocation, env=env, stdout=stdout, stderr=stderr, start_new_session=True)
                try:
                    if daemon_mode:
                        deadline = (started if recovery_mode else time.monotonic())+plan['wall_seconds']
                        while time.monotonic()<deadline:
                            state=json.loads((queue/'.hrns/queue.record').read_text())
                            if checkpoint and checkpoint.reached.is_set() and 'owner_loss_checkpoint' not in result:
                                report_path=root/'repair-training'/f'{session}-2/report.json'
                                before=report_path.read_bytes();record=json.loads(before)
                                if len(record['rounds'])!=1 or record['rounds'][0]['status']!='evaluated':
                                    raise RuntimeError('owner-loss boundary differs from frozen condition')
                                offset=0 if args.fixture else read_receipt(base/'broker/budget.json')['requests']
                                result['owner_loss_checkpoint']={'report':str(report_path.relative_to(root)),
                                    'sha256':hashlib.sha256(before).hexdigest(),'broker_requests':offset}
                                worker.kill();worker.wait(timeout=10);checkpoint.release.set()
                                if args.fixture:
                                    finishes=[i+1 for i,m in enumerate(messages) if any(t.get('function',{}).get('name')=='finish' for t in m.get('choices',[{}])[0].get('message',{}).get('tool_calls',[]))]
                                    (base/'fixture.json').write_text(json.dumps(messages[finishes[1]:-1]))
                                worker=subprocess.Popen(invocation,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
                                continue
                            if recovery_mode and 'owner_loss_checkpoint' in result:
                                terminal=len(state['jobs'])==3 and state['jobs'][-1]['status'] in ('returned','failed','unknown')
                            else:
                                terminal=state['jobs'][0]['status'] in ('returned','failed','unknown')
                            if terminal:
                                result['queue_jobs']=state['jobs']
                                result['queue_job']=state['jobs'][-1]
                                stop(worker)
                                break
                            if worker.poll() is not None:
                                break
                            time.sleep(.05)
                        else:
                            raise subprocess.TimeoutExpired(invocation,plan['wall_seconds'])
                        result['worker_exit']=worker.wait(timeout=10)
                    else:
                        result['worker_exit'] = worker.wait(timeout=plan['wall_seconds'])
                except subprocess.TimeoutExpired:
                    result['timed_out'] = True
                    stop(worker)
                    result['worker_exit'] = worker.returncode
        deployment_session=session
        recorded_pair=None
        if recovery_mode and result.get('queue_jobs') and len(result['queue_jobs'])==3:
            deployment_session=result['queue_jobs'][2]['session'];plan['pipeline_sequence']=1
        if dynamic_agent:
            reports=recorded_reports(root,result['queue_jobs'],'pipeline_reports')
            if plan.get('repair_api')=='queue_repair_chain_auto' and plan['runtime_revision']['original_source']=='retained/extract.lua':
                if len(result['queue_jobs'])!=1:
                    raise RuntimeError('expected one native repair chain job')
                source_job=result['queue_jobs'][0]
                source=[row for row in reports if row['report'].get('status')=='partial']
                suffix=[row for row in reports if row['report'].get('status')=='completed']
                if (len(source)!=1 or len(suffix)!=1 or len(reports)!=2
                    or source_job.get('repair_suffix_report')!=suffix[0]['path']
                    or source_job.get('repair_confined_effects_verified') is not True):
                    raise RuntimeError('native repair suffix receipt is missing or inconsistent')
                recorded_pair=(source[0]['report'],suffix[0]['report'])
                deployment_session=suffix[0]['session']
            elif plan.get('repair_api')=='queue_repair_chain' and plan['runtime_revision']['original_source']=='retained/extract.lua':
                source_jobs=[job for job in result['queue_jobs'] if job.get('repair_plans')]
                suffix_jobs=[job for job in result['queue_jobs'] if job.get('repair_origin')]
                if len(source_jobs)!=1 or len(suffix_jobs)!=1:
                    raise RuntimeError('expected one recorded repair source and suffix job')
                source=[row for row in reports if row['job_id']==source_jobs[0]['id']
                        and row['report'].get('status')=='partial']
                suffix=[row for row in reports if row['job_id']==suffix_jobs[0]['id']
                        and row['report'].get('status')=='completed']
                if len(source)!=1 or len(suffix)!=1 or len(reports)!=2:
                    raise RuntimeError('expected one partial source and one completed repaired suffix')
                recorded_pair=(source[0]['report'],suffix[0]['report'])
                deployment_session=suffix[0]['session']
            else:
                completed=[row for row in reports if row['report'].get('status')=='completed'
                           and len(row['report'].get('steps',[]))==6]
                if len(completed)!=1:
                    raise RuntimeError('expected one recorded completed six-stage pipeline')
                deployment_session=completed[0]['session']
                leaf=Path(completed[0]['report']['run']).name
                prefix=f'invoices-{deployment_session}-'
                if not leaf.startswith(prefix) or not leaf[len(prefix):].isdigit():
                    raise RuntimeError('completed report has unexpected run identity')
                plan['pipeline_sequence']=int(leaf[len(prefix):])
        if tui_mode:
            with mock.patch.object(subprocess,'run',side_effect=remote_database_verifier(
                    subprocess.run,plan['docker'],plan['image'])) as patched:
                checks, details, pipeline = grade(root, base, plan, site, store,
                                                  session=deployment_session, recorded_pair=recorded_pair)
            checks['independent_mountless_database_verifier_used_once']=patched.call_count==1
            checks['tui_ordinary_entry_and_review']=result.get('worker_exit')==0 and all(result.get('tui',{}).values())
            if plan.get('host_topology'):
                checks['host_process_topology_observed']=result.get('host_topology_passed') is True
            if plan.get('docker_topology'):
                checks['owned_docker_container_memory_observed']=result.get('docker_topology_passed') is True
        else:
            checks, details, pipeline = grade(root, base, plan, site, store, session=deployment_session)
        if daemon_mode:
            checks['queued_native_parent_returned']=result.get('queue_job',{}).get('status')=='returned' and result['queue_job'].get('session')==deployment_session
        if recovery_mode:
            jobs=result.get('queue_jobs',[])
            checks['owner_loss_and_typed_continuation']=len(jobs)==3 and [j['status'] for j in jobs]==['unknown','returned','returned'] and jobs[1].get('pipeline_outcome')=='blocked' and jobs[1].get('request_settlement',{}).get('main_calls')==0 and jobs[2].get('harness_outcome')=='finished'
            marker=result.get('owner_loss_checkpoint',{})
            archive=root/'repair-training'/f'{session}-2/resume-1-before.json'
            checks['checkpoint_exact_and_only_once']=archive.is_file() and digest(archive)==marker.get('sha256') and checkpoint.visits==['/round-1-complete']
            builder=json.loads((root/'repair-training'/f'{session}-2/report.json').read_text())
            checks['declared_deployment_link_completed']=builder.get('deployment',{}).get('status')=='completed' and builder['deployment'].get('pipeline_report')==pipeline.get('run','')+'/report.json' and builder['deployment']['pipeline_report'] in jobs[2].get('pipeline_reports',[])
        result.update(checks=checks, grading_details=details, pipeline=pipeline)
        if 'cloud_generation' in plan:
            from native_cloud_generated import grade as grade_cloud
            checks['drive_ids_names_and_folders']=grade_cloud(root,plan,store)
            checks['pipeline_s3_put_signed']=any(r['method']=='PUT' and r['path']=='/reports/2026-09.duckdb' and r['valid'] for r in store.state['s3_requests'])
            checks['oauth_refresh_exercised']=store.state['refreshes']>=2
        if 'training' in plan:
            try:
                checks['generated_candidate_scored_and_deployed'], result['training'] = grade_training(root, plan, pipeline)
                checks['generated_tool_heldout_replay'], result['generated_replay'] = replay_generated(root, base, plan)
            except Exception as error:
                checks['generated_candidate_scored_and_deployed'] = False
                details['training'] = type(error).__name__
            checks['training_spec_unchanged'] = digest(root / 'training.json') == frozen_training
        checks['frozen_inputs_unchanged'] = (digest(root / 'failure.json') == frozen_failure
            and digest(root / 'broker.lua') == frozen_plugin if dynamic_agent
            else digest(root / 'pipeline.json') == frozen_spec and digest(root / 'broker.lua') == frozen_plugin)
        checks['text_inputs_unchanged'] = all(digest(root/name) == value for name,value in frozen_text.items())
        if 'runtime_revision' in plan:
            if dynamic_agent:
                expected=dict(plan['trainings'][0]['specification'])
                expected.pop('revision',None)
                if plan.get('repair_api') in ('run_pipeline_with_repair','queue_repair_chain','queue_repair_chain_auto'):
                    from native_agent_revision_grade import grade_recorded_auto_repair, grade_recorded_repair_plan
                    grader=(grade_recorded_auto_repair if plan.get('repair_api')=='queue_repair_chain_auto'
                            else grade_recorded_repair_plan)
                    checks['runtime_failure_revised_tested_and_deployed'],result['runtime_revision']=grader(
                        root,result['queue_jobs'],expected,plan['runtime_revision']['original_source'])
                else:
                    checks['runtime_failure_revised_tested_and_deployed'],result['runtime_revision']=grade_recorded_revision(
                        root,result['queue_jobs'],expected,plan['runtime_revision']['original_source'],
                        plan['specification'])
                checks['all_training_inputs_unchanged']=all(digest(root/name)==value for name,value in frozen_many.items()
                    if name!=plan['trainings'][0]['path'])
            else:
                from native_runtime_revision import grade_revision
                checks['runtime_failure_revised_tested_and_deployed'],result['runtime_revision']=grade_revision(root,plan,pipeline,session=session)
                checks['all_training_inputs_unchanged']=all(digest(root/name)==value for name,value in frozen_many.items())
        elif 'trainings' in plan:
            from native_generated_all import grade_all,replay_all
            checks['all_generated_candidates_scored_and_deployed'],result['trainings']=grade_all(root,plan,pipeline,store)
            checks['all_training_inputs_unchanged']=all(digest(root/name)==value for name,value in frozen_many.items())
            if checks['all_generated_candidates_scored_and_deployed'] and checks['six_steps_completed']:
                checks['all_retained_tools_replay'],result['all_generated_replay']=replay_all(root,base,plan,site,store,urls)
            else:checks['all_retained_tools_replay']=False
        if plan.get('repair_api') in ('run_pipeline_with_repair','queue_repair_chain','queue_repair_chain_auto'):
            events=[json.loads(line) for job in result['queue_jobs']
                    for line in (root/'.hrns'/f'{job["session"]}.jsonl').read_text().splitlines()]
        else:
            events = [json.loads(line) for line in (root / '.hrns'/f'{deployment_session}.jsonl').read_text().splitlines()]
        if tui_mode:
            checks['no_mandatory_approval_wait']=not any(e.get('type')=='approval_needed' for e in events)
        if agent_tui:
            foreground=result.get('foreground_events') or []
            tool_names=[e.get('name') for e in foreground if e.get('type')=='tool_start']
            if plan.get('repair_api')=='queue_repair_chain_auto':
                checks['foreground_agent_queued_repair_once']=(tool_names.count('queue_repair_chain')==1
                    and tool_names.count('queue_repaired_pipeline')==0
                    and not any(name in tool_names for name in ('queue_job','queue_pipeline','queue_harness','run_pipeline','build_harness')))
            elif plan.get('repair_api')=='queue_repair_chain':
                checks['foreground_agent_queued_repair_once']=(tool_names.count('queue_repair_chain')==1
                    and tool_names.count('queue_repaired_pipeline')==1
                    and not any(name in tool_names for name in ('queue_job','queue_pipeline','queue_harness','run_pipeline','build_harness')))
            elif plan.get('repair_api')=='run_pipeline_with_repair':
                checks['foreground_agent_queued_repair_once']=(tool_names.count('queue_job')==1
                    and tool_names.count('queue_repaired_pipeline')==1
                    and not any(name in tool_names for name in ('queue_pipeline','queue_harness','run_pipeline','build_harness')))
            else:
                checks['foreground_agent_queued_repair_once']=tool_names.count('queue_job')==1 and not any(
                    name in tool_names for name in ('queue_pipeline','queue_harness','run_pipeline','build_harness'))
            checks['foreground_auto_followup_once']=(
                sorted(id for e in foreground if e.get('type')=='tui_queue_followup_start'
                       for id in e.get('ids',[]))==sorted(job['id'] for job in result['queue_jobs'])
                if dynamic_agent else sum(e.get('type')=='tui_queue_followup_start' and
                    'repair' in e.get('ids',[]) for e in foreground)==1)
            checks['foreground_no_mandatory_approval_wait']=not any(
                e.get('type')=='approval_needed' for e in foreground)
        calls = [e.get('name') for e in events if e.get('type') == 'tool_start']
        if plan.get('repair_api')=='queue_repair_chain_auto':
            checks['planned_pipelines_no_root_mutations']=(len(result['queue_jobs'])==1
                and result['queue_jobs'][0].get('repair_start') is not None
                and result['queue_jobs'][0].get('repair_chain_outcome')=='completed'
                and result['queue_jobs'][0].get('repair_suffix_outcome')=='completed'
                and not any(n in calls for n in ('exec','write','edit','run_subagent','deploy_harness')))
        elif plan.get('repair_api')=='queue_repair_chain':
            checks['planned_pipelines_no_root_mutations']=(len(result['queue_jobs'])==2
                and result['queue_jobs'][0].get('repair_start') is not None
                and result['queue_jobs'][0].get('repair_chain_outcome')=='plan_ready'
                and result['queue_jobs'][1].get('pipeline_start') is not None
                and not any(n in calls for n in ('exec','write','edit','run_subagent','deploy_harness')))
        elif plan.get('repair_api')=='run_pipeline_with_repair':
            checks['planned_pipelines_no_root_mutations']=(calls.count('run_pipeline_with_repair')==1
                and calls.count('run_pipeline')==0
                and not any(n in calls for n in ('exec','write','edit','run_subagent','deploy_harness')))
        else:
            checks['planned_pipelines_no_root_mutations'] = calls.count('run_pipeline') == (1 if recovery_mode else (2 if 'runtime_revision' in plan else 1)) and not any(n in calls for n in (['exec','run_subagent','deploy_harness'] if dynamic_agent else ['exec', 'write', 'edit', 'run_subagent', 'deploy_harness']))
        if 'runtime_revision' not in plan:
            checks['one_pipeline_no_root_mutations']=checks.pop('planned_pipelines_no_root_mutations')
        if 'training' in plan:
            checks['one_builder'] = calls.count('build_harness') == 1
        if 'runtime_revision' in plan:
            checks['one_runtime_revision_builder']=(
                len(result['queue_jobs'])==1 and result['queue_jobs'][0].get('repair_start') is not None
                and len(result['queue_jobs'][0].get('harness_reports',[]))==1
                if plan.get('repair_api')=='queue_repair_chain_auto' else
                len(result['queue_jobs'])==2 and result['queue_jobs'][0].get('repair_start') is not None
                and len(result['queue_jobs'][0].get('harness_reports',[]))==1
                if plan.get('repair_api')=='queue_repair_chain' else
                calls.count('run_pipeline_with_repair')==1 and calls.count('repair_pipeline_step')==0 and calls.count('build_harness')==0
                if plan.get('repair_api')=='run_pipeline_with_repair' else
                calls.count('repair_pipeline_step')==1 and calls.count('build_harness')==0
                if plan.get('repair_api')=='repair_pipeline_step' else calls.count('build_harness')==1)
        elif 'trainings' in plan:
            checks['six_builders']=calls.count('build_harness')==len(plan['trainings'])==6
        if lazy_tui:
            expected=[step['model'] for step in plan['specification']['steps']]
            received=[]
            routes_complete=len(pipeline['steps'])==len(expected)
            for declared,row in zip(expected,pipeline['steps']):
                receipt=row.get('model_receipt') or {}
                routes=receipt.get('requested_models')
                complete=(receipt.get('requested_models_complete') is True and
                          isinstance(routes,list) and
                          len(routes)==receipt.get('requests') and
                          len(routes)>0 and routes==[declared]*len(routes))
                routes_complete &= complete
                received.append(routes if isinstance(routes,list) else [])
            checks['per_step_request_routes']=routes_complete
            result['durable_step_requested_models']=received
            usage=result['queue_job'].get('usage') or {}
            measured=(type(usage.get('requests')) is int and type(usage.get('tokens')) is int and
                      usage.get('estimated') is False and usage.get('usage_complete') is True and
                      0<usage['requests']<=plan['worker_config']['max_requests'] and
                      0<usage['tokens']<=plan['worker_config']['max_total_tokens'])
            checks['bounded_measured_usage']=measured
            result['durable_usage']=usage
        elif not args.fixture:
            result['budget'] = read_receipt(broker_run / 'budget.json')
            receipts = list_receipt_names(broker_run,'request')
            result['requested_models'] = [read_receipt(broker_run/name)['model'] for name in receipts]
            result['completion_observations'] = [read_receipt(broker_run/name)['model_observation'] for name in list_receipt_names(broker_run,'completion')]
            try:
                cursor = result.get('owner_loss_checkpoint',{}).get('broker_requests',0) + plan['worker_config']['max_requests'] - pipeline['budget_before']['requests_remaining']
                route_ok = True
                for specification, row in zip(plan['specification']['steps'], pipeline['steps']):
                    count = row['model_receipt']['requests']
                    actual = [read_receipt(broker_run / f'request-{i}.json')['model'] for i in range(cursor + 1, cursor + count + 1)]
                    route_ok &= count > 0 and actual == [specification['model']] * count
                    cursor += count
                checks['per_step_request_routes'] = route_ok and len(pipeline['steps']) == 6
            except Exception:
                checks['per_step_request_routes'] = False
        # Bound scan to retained artifacts/logs. Raw child model inputs are not retained.
        sensitive = [*values.values(), *site.state['sessions'], (base / 'certs/client.key').read_text()]
        sensitive += list(store.state.get('access_tokens',{}))
        sensitive += [quote(s, safe='') for s in sensitive]
        exposed = [p for p in root.rglob('*') if p.is_file()] + [base / 'worker.stdout', base / 'worker.stderr']
        exposed += [p for p in (base/'browser-replay').rglob('*') if p.is_file()]
        exposed += [p for p in (base/'csv-replay').rglob('*') if p.is_file()]
        exposed += [p for p in (base/'all-replay').rglob('*') if p.is_file()]
        checks['no_secret_leak_observed_in_retained_outputs'] = not any(value.encode() in p.read_bytes() for p in exposed for value in sensitive)
        result['http_audit'] = {'portal': site.audit, 'storage': store.audit}
        result['passed'] = all(checks.values()) and result.get('worker_exit') == 0 and not result.get('timed_out')
    except Exception as error:
        result['passed'] = False
        result['error'] = type(error).__name__ + ': ' + str(error)[:1000]
    finally:
        stop(worker)
        if tui_mode and broker_run == base/'broker':
            runs=list(base.glob('hrns-terminal-*/broker/budget.json'))
            if len(runs)==1: broker_run=runs[0].parent
        # Cleanup only, no model requests or pipeline replay. Existing ownership
        # checks decide whether a recorded container can be removed.
        if (base / 'workspace/.hrns/native-executor.record').exists() and (base / 'worker.json').exists():
            (base / 'cleanup-fixture.json').write_text('[]')
            try:
                cleanup = subprocess.run([plan['binary'], '--preset', 'full', '--root', str(base / 'workspace'),
                    '--config', str(base / 'worker.json'), '--no-exec', '--fixture', str(base / 'cleanup-fixture.json'), '--list-tools'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
                result['cleanup_exit'] = cleanup.returncode
                if cleanup.returncode:
                    result['passed'] = False
            except Exception as error:
                result['cleanup_error'] = type(error).__name__
                result['passed'] = False
        stop(broker)
        if checkpoint:checkpoint.close()
        for server in [site, store]:
            if server is not None:
                server.shutdown()
                server.server_close()
        if not args.fixture and (broker_run / 'budget.json').exists():
            try:
                result['budget'] = read_receipt(broker_run / 'budget.json')
            except Exception as error:
                result['budget_error'] = type(error).__name__
                result['passed'] = False
        result['wall_seconds'] = round(time.monotonic() - started, 3)
        protected = list(values.values())
        if site is not None:
            protected.extend(site.state['sessions'])
        if store is not None:
            protected.extend(store.state.get('access_tokens',{}))
        if (base / 'certs/client.key').exists():
            protected.append((base / 'certs/client.key').read_text())
        def scrub(value):
            if isinstance(value, str):
                for secret in protected:
                    value = value.replace(secret, '[redacted]').replace(quote(secret, safe=''), '[redacted]')
                return value
            if isinstance(value, dict):
                return {scrub(k): scrub(v) for k, v in value.items()}
            if isinstance(value, list):
                return [scrub(v) for v in value]
            return value
        result = scrub(result)
        result['status'] = 'passed' if result.get('passed') else 'failed'
        args.output.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps({'status': result['status'], 'checks': result.get('checks'), 'budget': result.get('budget'), 'error': result.get('error')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
