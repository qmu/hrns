"""Actual Pi/OpenCode common-model settings capture; synthetic provider, no quality ranking."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from container_worker import Docker, Workspace
from frontend_memory import NativeFrontend
from probe_linux_pi import PiFrontend
from probe_codex_model_settings import Handler, MARKER

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


class TransientHandler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=1048576:self.send_error(400);return
        body=json.loads(self.rfile.read(length))
        with self.server.lock:self.server.requests.append(dict(path=self.path,body=body))
        raw=b'{"error":{"message":"synthetic transient provider failure"}}'
        self.send_response(503);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)


def no_retry_control(report):
    candidate=report.get('candidate',{})
    return (report.get('native_error_observed') is True and report.get('requests')==1
        and all(candidate.get(k) is False for k in ('candidate_timed_out','candidate_oom_killed','candidate_output_truncated'))
        and all(report.get(k) is True for k in ('candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped'))
        and bool(report.get('absence')) and all(x.get('absent') is True for x in report['absence']))


def run(output, client, restrict_tools=False, disable_retries=False, transient=False, model_limits=False, model="claude-sonnet-4-6"):
    output.mkdir(mode=0o700)
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes())
    plan = json.loads((ROOT / 'eval/evidence/frontend-memory-compare-plan-5.json').read_text())
    pi = json.loads((ROOT / 'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
    plan.update(model=model, reasoning_effort='high', pi_reasoning_summary=None,
                pi_modules=str(Path(pi['pi_native_package']).parents[1]))
    opencode = json.loads((ROOT / 'eval/evidence/hrns-linux-current-20261113/opencode-artifact.json').read_text())
    plan['opencode'] = opencode['path']
    if model_limits:
        plan['opencode_model_limits']=dict(context=200000,output=4096);plan['opencode_observe_model']=True
    if disable_retries:
        plan['pi_disable_retries']=True;plan['opencode_disable_retries']=True
    if restrict_tools:plan['opencode_allowed_tools']=['read','write','edit','shell']
    assert hashlib.sha256(Path(plan['opencode']).read_bytes()).hexdigest() == opencode['sha256']
    write(output / 'plan.json', dict(client=client, model=plan['model'], effort='high', pi_summary=None,
          restrict_tools=restrict_tools,disable_retries=disable_retries,transient_failure=transient,observe_model_limits=model_limits,
          output=4096, context=200000, wall_seconds=45, external_model_requests=0,
          client_version='Pi1.3.0' if client == 'pi' else 'OpenCode2.2.6'))
    server = ThreadingHTTPServer(('127.0.0.1', 0), TransientHandler if transient else Handler)
    server.model, server.requests, server.lock = plan['model'], [], threading.Lock()
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    native = workspace = None
    report = dict(status='inconclusive', external_model_requests=0, client=client)
    try:
        private = output / 'private'
        private.mkdir(mode=0o700)
        workspace = Workspace(Docker(plan['docker']), plan['helper_image'], private, mib=16, inodes=512)
        cls = PiFrontend if client == 'pi' else NativeFrontend
        if client=='opencode' and (restrict_tools or disable_retries or model_limits):
            from probe_linux_delegated_clients import DelegatedOpenCode
            cls=DelegatedOpenCode
        native = cls(plan, dict(frontend=client, max_requests=4, candidate_memory_mib=1024, candidate_pids=128,
                     context_window=200000, max_output=4096), workspace, output, time.monotonic()+45,
                     prompt='Return the synthetic settings marker.')
        native.start_route(server.server_port)
        result = native.run('synthetic-only')
        report['candidate'] = result
        if model_limits:
            inventory=output/'model-inventory';workspace.export(inventory,exclude_build_outputs=True)
            limits=json.loads((inventory/'.opencode-model-limits.json').read_text())
            report['effective_model_limits']=limits
            report['model_limits_confirmed']=(limits.get('limit',{}).get('context')==200000 and limits.get('limit',{}).get('output')==4096
                and limits.get('selection',{}).get('providerID')=='openai' and limits.get('selection',{}).get('id')==plan['model'])
        rows=[json.loads(line) for line in (output/'candidate.stdout').read_text().splitlines() if line.strip()]
        report['native_error_observed']=any(row.get('type')=='error' or (row.get('type')=='message_end' and row.get('message',{}).get('stopReason')=='error') for row in rows)
        if client == 'pi':
            report['native_terminal'] = result['events'].get('turn_completed') is True
        else:
            from probe_linux_opencode import native_completion
            report['native_terminal'] = native_completion((output/'candidate.stdout').read_bytes())
        report['completed'] = (result['candidate_exit_code'] == 0 and report['native_terminal'] and result['events']['final_text'] == MARKER
            and not any(result[k] for k in ('candidate_timed_out','candidate_output_truncated','candidate_oom_killed')))
    except Exception as error:
        report.update(error_type=type(error).__name__, reason=str(error)[:250])
    finally:
        report['resources'] = list(native.created) if native else []
        if native:
            report['resources'].append(('container',native.observer.name))
            report['candidate_cleanup_confirmed'] = native.close()
        if workspace:
            report['resources'].extend([('container',workspace.anchor),('volume',workspace.name)])
            try:
                workspace.close()
                report['workspace_cleanup_confirmed'] = True
            except Exception as error:
                report['workspace_cleanup_error'] = type(error).__name__
        server.shutdown(); server.server_close(); thread.join(3)
        report.update(requests=len(server.requests), fixture_stopped=not thread.is_alive())
        write(output/'requests.json',server.requests)
        if len(server.requests) == 1:
            body=server.requests[0]['body']
            report['observed']={k:body[k] for k in ('model','reasoning','include','max_output_tokens','text','store','stream') if k in body}
            report['actual_tool_names']=[t.get('name') for t in body.get('tools',[])]
            report['selected_tool_set_matches']=not restrict_tools or sorted(report['actual_tool_names'])==['edit','read','shell','write']
            report['effort_and_summary_match'] = body.get('reasoning') == {'effort':'high'}
        import subprocess
        from probe_claude_model_policy import object_absent
        report['absence']=[]
        for kind,name in report['resources']:
            check=subprocess.run([plan['docker'],kind,'inspect',name],capture_output=True,timeout=10)
            report['absence'].append(dict(kind=kind,name=name,absent=object_absent(check,kind,name)))
        if ((not model_limits or report.get('model_limits_confirmed')) and report.get('completed') and report.get('effort_and_summary_match') and report.get('selected_tool_set_matches') and len(server.requests)==1
                and all(report.get(k) for k in ('candidate_cleanup_confirmed','workspace_cleanup_confirmed','fixture_stopped'))
                and report['absence'] and all(x['absent'] for x in report['absence'])):
            report['status']='qualified_settings_only'
        if transient and disable_retries and no_retry_control(report):
            report['status']='qualified_no_retry'
        write(output/'result.json',report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--client',choices=['pi','opencode'],required=True)
    parser.add_argument('--restrict-tools',action='store_true')
    parser.add_argument('--disable-retries',action='store_true');parser.add_argument('--transient',action='store_true')
    parser.add_argument('--model-limits',action='store_true')
    parser.add_argument('--model',default='claude-sonnet-4-6',help='Synthetic route label; does not prove provider model support')
    args=parser.parse_args();result=run(args.output.resolve(),args.client,args.restrict_tools,args.disable_retries,args.transient,args.model_limits,args.model)
    print(json.dumps({k:v for k,v in result.items() if k not in ['candidate','resources','absence']},indent=2))
    raise SystemExit(result['status'] not in ['qualified_settings_only','qualified_no_retry'])
