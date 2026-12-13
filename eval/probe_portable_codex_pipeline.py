"""Actual pinned Codex -> native Rust parent -> synthetic Messages HTTP, coding control.
The Rust fixture is cfg(test) only and never loads vendor credentials.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

from native_messages_command_relay import SplitRelay
from probe_codex_common_coding import run, ROOT, write
from run_coding_comparison_v1 import Script

MARKER = 'NATIVE_PORTABLE_CODING_DONE'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        status = 200
        try:
            length = int(self.headers.get('Content-Length', '0'))
            assert 0 < length <= 1024 * 1024
            body = json.loads(self.rfile.read(length))
            with self.server.lock:
                self.server.requests.append(body)
                index = len(self.server.requests)
                assert self.path == '/v1/messages' and index <= 4
                assert self.headers['x-api-key'] == 'synthetic-portable-fixture-key'
                assert body['model'] == 'claude-sonnet-4-6' and body['max_tokens'] == 4096
                assert body['thinking'] == {'type': 'disabled'} and body['output_config'] == {'effort': 'high'}
                if self.server.task_name=='frame-repair':
                    from frame_task_v1.wire import blocks as frame_blocks
                    blocks=frame_blocks(index,body,self.server.client,self.server.command_relay.commands)
                else:
                    blocks = [b for m in body['messages'] for b in m['content']]
                    results = [b for b in blocks if b['type'] == 'tool_result']
                    assert len(results) == index - 1
                    if index >= 2:
                        assert any(b['tool_use_id'] == 'call1' and 'Implement pub fn run(input: &str) -> String' in b['content'] for b in results)
                    if index >= 3:
                        assert any(b['tool_use_id'] == 'call2' and 'src/lib.rs' in b['content']
                                   and (('Successfully wrote' if self.server.client=='pi' else 'written') in b['content'] or self.server.client=='opencode') for b in results)
                    if index == 4:
                        assert any(b['tool_use_id'] == 'call3' and 'test result: ok. 2 passed; 0 failed;' in b['content'] for b in results)
                        commands=self.server.command_relay.commands
                        assert len(commands)==1 and commands[0]['result']['exit_code']==0 and commands[0]['result']['cleanup_confirmed']
                        if self.server.client=='codex':
                            assert any(b['tool_use_id']=='call3' and 'exit_code=0 timed_out=false truncated=false' in b['content'] for b in results)
                    if index < 4:
                        item = self.server.script.complete({})['output'][0]
                        arguments=json.loads(item['arguments'])
                        name=item['name']
                        if self.server.client in ['pi','opencode'] and name=='exec':
                            name='bash' if self.server.client=='pi' else 'shell'; arguments=dict(command='cargo test --offline')
                        block = dict(type='tool_use', id=item['call_id'], name=name, input=arguments)
                    else:
                        block = (dict(type='tool_use',id='call4',name='plan',input=dict(finish=MARKER))
                                 if self.server.client=='hrns' else dict(type='text',text=MARKER))
                    blocks=[block]
                if self.server.text_prefix and index < 4:blocks.insert(0,dict(type='text',text='Performing the next verified operation.'))
                events = [dict(type='message_start', message=dict(model=self.server.reported_model or body['model'], usage=dict(
                    input_tokens=1, output_tokens=0, cache_read_input_tokens=3 if self.server.cached_usage else 0, cache_creation_input_tokens=5 if self.server.cached_usage else 0)))]
                for position,content in enumerate(blocks):
                    events.extend([dict(type='content_block_start',index=position,content_block=content),
                                   dict(type='content_block_stop',index=position)])
                events.extend([dict(type='message_delta',delta=dict(stop_reason='tool_use' if index<4 else 'end_turn'),usage=dict(output_tokens=2 if self.server.cached_usage else 1)),
                               dict(type='message_stop')])
                raw = b''.join(b'data: ' + json.dumps(e).encode() + b'\n\n' for e in events)
                self.server.responses.append(events)
        except Exception as error:
            self.server.failures.append(type(error).__name__)
            status, raw = 400, b'{"error":"synthetic upstream contract refused"}'
        self.send_response(status)
        self.send_header('Content-Type', 'text/event-stream' if status == 200 else 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def execute(output, client="codex", text_prefix=False, observe_config=False, different_reported_model=False, task_name="intervals", hrns_artifact=None, *, hrns_frontend=None, hrns_plan_overrides=None, frontend_factory_override=None, usage_mode="uncached"):
    if usage_mode not in ('uncached','cached') or usage_mode=='cached' and task_name!='frame-repair':raise ValueError('explicit frame-only synthetic usage mode required')
    output.mkdir(mode=0o700)
    (output / 'driver.py').write_bytes(Path(__file__).read_bytes())
    fixture_dir = output / 'rust-fixture'
    fixture_dir.mkdir(mode=0o700)
    upstream = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    upstream.lock, upstream.requests, upstream.responses, upstream.failures = threading.Lock(), [], [], []
    upstream.reported_model="synthetic-reported-revision" if different_reported_model else None
    upstream.client=client
    upstream.task_name=task_name
    upstream.cached_usage=usage_mode=="cached"
    upstream.text_prefix=text_prefix
    if task_name=='frame-repair':upstream.script=None
    elif task_name=='build_graph':
        from build_graph_script import BuildGraphScript
        upstream.script=BuildGraphScript()
    else:upstream.script = Script('hrns', task_name, 'claude-sonnet-4-6')
    thread = threading.Thread(target=upstream.serve_forever)
    thread.start()
    process = None
    report = dict(status='inconclusive', external_model_requests=0, driver_reads_vendor_credentials=False,
                  track='actual pinned client/native Rust test parent/synthetic Messages HTTP; supplied coding reference')
    command = ['cargo', 'test', '--all-features', '--bin', 'hrns-control',
               'controller::portable_fixture::pinned_codex_native_messages_roundtrip', '--', '--exact', '--ignored', '--nocapture']
    write(output / 'fixture-invocation.json', command)
    with (output / 'fixture.stdout').open('wb') as stdout, (output / 'fixture.stderr').open('wb') as stderr:
        try:
            environment = dict(os.environ, HRNS_PORTABLE_FIXTURE_DIR=str(fixture_dir),HRNS_PORTABLE_FIXTURE_USAGE=usage_mode,
                               HRNS_PORTABLE_FIXTURE_UPSTREAM=f'http://127.0.0.1:{upstream.server_port}/v1/messages',
                               HRNS_PORTABLE_FIXTURE_PROFILE={'pi':'pi-anthropic-text-v1','opencode':'opencode-anthropic-text-v1','codex':'codex-anthropic-text-mcp-v1','hrns':'hrns-strict-v1'}[client])
            process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=stdout, stderr=stderr, start_new_session=True)
            deadline = time.monotonic() + 90
            while not (fixture_dir / 'ready.json').exists():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('Rust fixture startup')
                time.sleep(.05)
            access = json.loads((fixture_dir / 'ready.json').read_text())
            port = int(access['host'].rsplit(':', 1)[1])
            def factory(model, task):
                assert model == 'claude-sonnet-4-6' and task == task_name
                relay = SplitRelay(port, None, output / 'cell', 'unused', model_timeout=15, model_protocol='hrns-responses' if client=='hrns' else 'responses',
                                   model_capability=access['token'] if client=='hrns' else None)
                # The common synthetic runner counts requests; this relay retains hashes only.
                relay.requests = relay.model_rows
                upstream.command_relay=relay
                return relay
            from probe_codex_common_coding import Frontend
            frontend=Frontend
            if client=='pi':
                from probe_linux_delegated_clients import DelegatedPi
                def frontend(plan,cell,*args,**kwargs):
                    prior=json.loads((ROOT/'eval/evidence/file-goal-comparison-20261113/plan.json').read_text())
                    plan=dict(plan,pi_modules=str(Path(prior['pi_native_package']).parents[1]),pi_reasoning_summary=None,pi_disable_retries=True)
                    cell=dict(cell,max_output=4096,context_window=200000,command_wall=20)
                    return DelegatedPi(plan,cell,*args,**kwargs)
            if client=='opencode':
                from probe_linux_delegated_clients import DelegatedOpenCode
                def frontend(plan,cell,*args,**kwargs):
                    artifact=json.loads((ROOT/'eval/evidence/hrns-linux-current-20261113/opencode-artifact.json').read_text())
                    plan=dict(plan,opencode=artifact['path'],opencode_allowed_tools=['read','write','edit','shell'],opencode_disable_retries=True,
                              opencode_model_limits=dict(context=200000,output=4096))
                    return DelegatedOpenCode(plan,dict(cell,command_wall=20,max_requests=4),*args,**kwargs)
            if client=='hrns':
                from probe_linux_responses import NativeFrontend as HrnsResponses
                class PipelineHrns(HrnsResponses):
                    def candidate_args(self,token):
                        config,args=super().candidate_args(token)
                        config.update(max_requests=8,max_output_tokens=4096,max_total_tokens=2000000,command_timeout_secs=20,max_retries=0)
                        write(self.directory/'hrns.json',config)
                        if observe_config:
                            observer=self.directory/'configuration-observer.lua'
                            observer.write_text("-- hrns-plugin: policy\nlocal emitted=false\nhrns.on('before_request',function(_,state)\n if not emitted then\n emitted=true\n local c=hrns.config\n hrns.emit(state,{type='effective_configuration',values={context_bytes=c.context_bytes,tool_output_bytes=c.tool_output_bytes,max_retries=c.max_retries,max_requests=c.max_requests,max_output_tokens=c.max_output_tokens,max_total_tokens=c.max_total_tokens}})\n end\nend)\n")
                            at=args.index('--entrypoint');args[at:at]=['--mount',f'type=bind,src={observer.resolve()},dst=/configuration-observer.lua,readonly']
                            at=args.index('-p');args[at:at]=['--plugin','/configuration-observer.lua']
                        return config,args
                    def run(self,token,**options):
                        result=super().run(token,**options)
                        rows=[json.loads(line) for line in (self.directory/'candidate.stdout').read_text().splitlines() if line.strip()]
                        done=[row['event'] for row in rows if row.get('event',{}).get('type')=='done']
                        metadata=json.loads(self.docker.run(['inspect',self.candidate]))[0]
                        result['applied_host_policy']={k:metadata['HostConfig'].get(k) for k in ['Memory','MemorySwap','PidsLimit','NanoCpus','ReadonlyRootfs']}
                        result['effective_configuration']=[row['event']['values'] for row in rows if row.get('event',{}).get('type')=='effective_configuration']
                        result['events']=dict(turn_completed=bool(done) and done[-1].get('status')=='completed',
                            final_text=done[-1].get('text') if done else None,tool_calls=[row['event'] for row in rows if row.get('event',{}).get('type')=='tool_end'])
                        return result
                def frontend(plan,cell,*args,**kwargs):
                    artifact_path=hrns_artifact or ROOT/'eval/evidence/hrns-native-linux-20261115/build.json'
                    artifact=json.loads(artifact_path.read_text())
                    assert artifact['passed'] and hashlib.sha256(Path(artifact['binary']).read_bytes()).hexdigest()==artifact['binary_sha256']
                    if hrns_artifact is None:assert artifact['source_commit']=='001f62d295f3548e067fbeca9d3fd1474cca6c9c'
                    report['actual_client_artifact']={k:artifact[k] for k in ['source_commit','binary_sha256']}
                    plan=dict(plan,hrns=artifact['binary'],reasoning_effort='high',reasoning_summary=None,verbosity=None)
                    plan=dict(plan,**(hrns_plan_overrides or {}))
                    return (hrns_frontend or PipelineHrns)(plan,cell,*args,**kwargs)
            if frontend_factory_override is not None:frontend=frontend_factory_override
            report['synthetic_usage_mode']=usage_mode
            report['client']=client
            report['synthetic_reported_model']=upstream.reported_model
            report['comparison_settings']=dict(client_retries=0,api_input_allowance=200000,api_output_limit=4096,
                effective_context_boundary='unexercised',model_quality='unexercised')
            report['cell'] = run(output / 'cell', task_name, True, True, fixture_factory=factory,
                                 client_settings=dict(model='claude-sonnet-4-6', reasoning_effort='high', codex_reasoning_summary='none'),
                                 frontend_factory=frontend,frontend_kind=client,task_family="frame-v1" if task_name=="frame-repair" else "v2" if task_name=="build_graph" else "v1")
        except Exception as error:
            report.update(error_type=type(error).__name__, reason=str(error)[:250])
        finally:
            (fixture_dir / 'stop').write_text('stop\n')
            if process:
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=5)
                report['rust_fixture_exit'] = process.returncode
                try:
                    os.killpg(process.pid, 0)
                    report['rust_fixture_group_absent'] = False
                except ProcessLookupError:
                    report['rust_fixture_group_absent'] = True
            upstream.shutdown()
            upstream.server_close()
            thread.join(3)
            report.update(upstream_stopped=not thread.is_alive(), upstream_requests=len(upstream.requests), upstream_failures=upstream.failures)
            write(output / 'upstream-requests.json', upstream.requests)
            write(output / 'upstream-responses.json', upstream.responses)
            result = fixture_dir / 'fixture-result.json'
            if result.exists():
                report['native_parent'] = json.loads(result.read_text())
            cell = report.get('cell', {})
            if (cell.get('status') == 'qualified' and cell.get('candidate', {}).get('events', {}).get('final_text') == MARKER
                    and report.get('rust_fixture_exit') == 0 and report.get('rust_fixture_group_absent')
                    and report['upstream_stopped'] and report['upstream_requests'] == 4 and not report['upstream_failures']):
                report['status'] = 'qualified_synthetic_pipeline'
            write(output / 'result.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--client',choices=['codex','pi','opencode','hrns'],default='codex')
    parser.add_argument('--hrns-artifact',type=Path)
    parser.add_argument('--task',choices=['intervals','ledger','build_graph','frame-repair'],default='intervals')
    parser.add_argument('--text-prefix',action='store_true')
    parser.add_argument('--observe-config',action='store_true')
    parser.add_argument('--different-reported-model',action='store_true')
    args = parser.parse_args()
    result = execute(args.output.resolve(),args.client,args.text_prefix,args.observe_config,args.different_reported_model,args.task,args.hrns_artifact)
    print(json.dumps({k: v for k, v in result.items() if k != 'cell'}, indent=2))
    raise SystemExit(result['status'] != 'qualified_synthetic_pipeline')
