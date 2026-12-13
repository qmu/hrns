"""Current Codex Linux transport qualification using existing container isolation.

Scripted Responses only. No authentication store, real endpoint or model charge.
"""
import argparse
import hashlib
import json
import secrets
from pathlib import Path
import threading
import time
import uuid

from baseline_probe import capture
import subprocess
from codex_catalog import derive
from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend
from probe_missing_harnesses import Fixture, MARKER
from codex_gateway_loop import response_events

ROOT = Path(__file__).resolve().parents[1]


class ToolFixture(Fixture):
    """Two native exec calls; require matching successful receipts before advancing."""
    def __init__(self, model, marker):
        self.marker = marker
        self.verified_receipts = 0
        super().__init__('codex', model=model)

    def reply(self, path, body):
        with self.lock:
            self.requests.append(dict(path=path, body=body))
            sequence = len(self.requests)
            failure = (400, b'{"error":"native tool roundtrip contract refused"}')
            if sequence > 3:
                self.stop_requested.set()
                return failure
            if path != '/v1/responses' or body.get('model') != self.model or body.get('stream') is not True:
                return failure
            if sequence == 1:
                tools = [t for t in body.get('tools', []) if t.get('type') == 'function' and t.get('name') == 'exec_command']
                if len(tools) != 1:
                    return failure
            else:
                returned = [i for i in body.get('input', []) if isinstance(i, dict)
                            and i.get('type') == 'function_call_output'
                            and i.get('call_id') == f'fixture_exec_{sequence-1}']
                if len(returned) != 1:
                    return failure
                receipt = returned[0].get('output')
                # Native unified-exec receipt is text, not evaluator-invented success JSON.
                if not isinstance(receipt, str) or self.marker not in receipt or 'Process exited with code 0' not in receipt:
                    return failure
                self.verified_receipts += 1
            if sequence < 3:
                cmd = 'cat source.txt' if sequence == 1 else 'cp source.txt copied.txt && cat copied.txt'
                item = dict(type='function_call', id=f'fc_fixture_{sequence}', call_id=f'fixture_exec_{sequence}',
                            name='exec_command', arguments=json.dumps(dict(cmd=cmd, shell='/bin/sh', login=False,
                            workdir='/workspace', yield_time_ms=1000, max_output_tokens=1000)), status='completed')
            else:
                item = dict(type='message', id='msg_fixture_final', role='assistant', status='completed',
                            content=[dict(type='output_text', text=MARKER, annotations=[])])
            return 200, b''.join(response_events(self.model, [item], sequence))


def verify_artifact(workspace, output, marker):
    exported = output/'exported'
    # Workspace.export owns creation and refuses overwriting existing evidence.
    workspace.export(exported)
    expected = (marker+'\n').encode()
    return all((exported/name).is_file() and (exported/name).read_bytes() == expected
               for name in ('source.txt', 'copied.txt'))


def run(output, artifacts, tool_roundtrip=False):
    output.mkdir(mode=0o700)
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    registration = json.loads(artifacts.read_text())
    old = json.loads((ROOT/'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    plan = dict(old)
    for name in ['codex', 'rg']:
        item = registration['files'][name]
        assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest() == item['sha256']
        plan['codex' if name == 'codex' else 'codex_rg'] = item['path']
    docker = Docker(plan['docker'])
    name = 'hrns-codex-catalog-' + uuid.uuid4().hex
    report = dict(kind='codex_linux_transport_v1', external_model_requests=0,
                  package_version=registration['package_version'], status='inconclusive')
    fixture = native = workspace = None
    try:
        # Bundled catalog extraction is also isolated; no downloaded scripts run.
        argv = ['run','--rm','--name',name,'--label','io.hrns.probe='+name,'--pull=never',
                '--network','none','--read-only','--cap-drop=ALL','--security-opt','no-new-privileges:true',
                '--memory=512m','--memory-swap=512m','--cpus=1','--pids-limit=64',
                '--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=32m',
                '--tmpfs','/home/agent:rw,nosuid,nodev,noexec,size=32m',
                '--env','HOME=/home/agent','--env','TMPDIR=/tmp',
                '--mount','type=bind,src='+plan['codex']+',dst=/codex,readonly',
                '--entrypoint','/codex',plan['helper_image'],'--no-daemon','debug','models','--bundled']
        (output/'catalog-invocation.json').write_text(json.dumps(argv,indent=2)+'\n')
        report['phase'] = 'catalog_extraction'
        # Keep both full bounded streams even when the Docker CLI times out.
        raw = b''
        try:
            executed = capture([docker.program,*argv], ROOT, docker.environment, 25)
            raw = executed.stdout
            (output/'catalog.stderr').write_bytes(executed.stderr)
            report['catalog_exit_code'] = executed.returncode
            if executed.returncode != 0:raise ValueError('catalog command failed')
        except subprocess.TimeoutExpired as error:
            raw = error.output or b''
            (output/'catalog.stderr').write_bytes(error.stderr or b'')
            raise
        finally:
            (output/'catalog.stdout').write_bytes(raw)
        (output/'bundled-models.json').write_bytes(raw)
        catalog, changes = derive(json.loads(raw), plan['model'])
        catalog_path = output/'compat-models.json'
        catalog_path.write_text(json.dumps(catalog,separators=(',',':')))
        plan['codex_catalog'] = str(catalog_path)
        report['catalog_changes'] = changes
        marker = 'PUBLIC_SOURCE_' + secrets.token_hex(16)
        fixture = ToolFixture(plan['model'], marker) if tool_roundtrip else Fixture('codex', model=plan['model'])
        thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        workdir = output/'work';workdir.mkdir(mode=0o700)
        workspace = Workspace(docker, plan['helper_image'], workdir)
        source = output/'source';source.mkdir()
        (source/'README.md').write_text('Synthetic transport qualification only. No task grade.\n')
        if tool_roundtrip:
            (source/'source.txt').write_text(marker+'\n')
        workspace.seed(source)
        cell = dict(frontend='codex',max_requests=4,token_threshold=48000,
                    candidate_memory_mib=1024,candidate_pids=128)
        native = NativeFrontend(plan,cell,workspace,output,time.monotonic()+45,
                                prompt='Perform the prescribed native tool roundtrip.' if tool_roundtrip else 'Reply with exactly '+MARKER+'.')
        native.start_route(fixture.server_port)
        report['phase'] = 'candidate_transport'
        candidate = native.run('synthetic-local-only')
        report['candidate'] = candidate
        report['requests'] = len(fixture.requests)
        artifact_ok = True
        if tool_roundtrip:
            report['verified_receipts'] = fixture.verified_receipts
            artifact_ok = verify_artifact(workspace, output, marker)
            report.update(artifact_verified=artifact_ok, verified_receipts=fixture.verified_receipts)
            artifact_ok = artifact_ok and fixture.verified_receipts == 2
        report['status'] = 'transport_qualified' if (
            candidate['candidate_exit_code']==0 and not candidate['candidate_timed_out']
            and not candidate['candidate_output_truncated'] and not candidate['candidate_oom_killed']
            and candidate['events']['turn_completed']
            and candidate['events']['final_text'].strip()==MARKER
            and len(fixture.requests)==(3 if tool_roundtrip else 1) and artifact_ok) else 'failed'
    except Exception as error:
        report['error_type'] = type(error).__name__
    finally:
        if native is not None:report['candidate_cleanup_confirmed'] = native.close()
        if workspace is not None:
            try:workspace.close();report['workspace_cleanup_confirmed']=True
            except Exception as error:report.update(workspace_cleanup_confirmed=False,cleanup_error_type=type(error).__name__)
        if fixture is not None:
            fixture.shutdown();fixture.server_close();thread.join(3)
            (output/'requests.json').write_text(json.dumps(fixture.requests,indent=2)+'\n')
            report['fixture_stopped']=not thread.is_alive()
        try:
            # Only this invocation's catalog container may be removed.
            remaining = docker.run(['ps','-aq','--filter','name=^/'+name+'$']).strip()
            if remaining:docker.run(['rm','-f',name])
            report['catalog_cleanup_confirmed']=not docker.run(['ps','-aq','--filter','name=^/'+name+'$']).strip()
        except Exception:report['catalog_cleanup_confirmed']=False
        if report['status']=='transport_qualified' and not all(report.get(k) for k in [
            'candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped','catalog_cleanup_confirmed']):
            report['status']='inconclusive'
        report['tool_roundtrip'] = tool_roundtrip
        report['scope']='Scripted native shell read/copy with independent volume export; not a coding grade or security certification. Current Linux release, explicitly derived standard-Responses catalog; not unchanged native behavior, task quality or macOS qualification.'
        (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--artifacts',type=Path,required=True)
    parser.add_argument('--tool-roundtrip', action='store_true')
    args=parser.parse_args();result=run(args.output.resolve(),args.artifacts,args.tool_roundtrip)
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['status']=='transport_qualified' else 1)
