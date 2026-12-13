"""Reuse qualified native clients; freeze task-specific launch configuration.

Rendering needs no provider, Docker process, credential or inference. Capture-only
instances deliberately refuse run(). Registered instances compare before create.
"""
import json
import hashlib
from pathlib import Path
from effective_frontend import rendered_bundle, require_registered_bundle
from probe_codex_common_coding import Frontend as CodexBase
from probe_linux_delegated_clients import DelegatedPi, DelegatedOpenCode
from probe_linux_responses import NativeFrontend as HrnsBase
from probe_linux_claude import Frontend as ClaudeBase
from .comparison import CLIENTS, LIMITS, MODEL

def prompt_for(task_name):
    from .task_registry import selected
    marker=selected(task_name)[2]
    if task_name in ('csv-record','ttl-cache'):
        return ('Read README.md and repair src/lib.rs according to its full specification. Preserve README.md, Cargo.toml and tests/public.rs. '
            'Add at least one focused behavioral regression test. After final edits run cargo test --offline as one foreground command '
            'and inspect its result. Finish natively with a brief report of changes and observed checks. No exact final-text marker is required.')
    if task_name=='graph-build':
        return ('Read README.md and implement its complete build-graph specification. Preserve README.md and Cargo.toml. '
            'Add at least one focused behavioral regression test. After final edits run cargo test --offline '
            'as one foreground command and inspect its result. Finish natively and briefly report changes and observed checks. '
            'No exact final-text marker is required.')
    return ('Read README.md and repair the existing repository according to its complete specification. '
          'Preserve Cargo.toml and tests/public.rs. Add at least one focused regression test. '
          'After final edits run cargo test --offline as one foreground command and inspect its result. '
          'Do not claim success from a test count alone. When all requirements are verified, '
          'finish natively and make the entire final report exactly ' + marker + '.')

PROMPT=prompt_for('frame-repair')


class FrozenLaunch:
    client = None

    def candidate_args(self, token):
        if self.cell.get('frontend') != self.client or self.prompt != prompt_for(self.plan.get('frame_task_name','frame-repair')):
            raise ValueError('frame client or prompt differs from fixed launch')
        config, args = super().candidate_args(token)
        if self.client == 'hrns':
            config.update(max_requests=LIMITS['requests'], max_output_tokens=LIMITS['max_output_tokens'],
                max_total_tokens=LIMITS['max_tokens'], max_retries=0, context_bytes=49152,
                command_timeout_secs=LIMITS['command_wall_secs'], http_timeout_secs=LIMITS['provider_timeout_secs'])
            if self.plan.get('frame_task_name') in ('graph-build','csv-record','ttl-cache'):
                config.update(context_bytes=262144,recoverable_compaction=True,automatic_native_compaction=True)
            (self.directory/'hrns.json').write_text(json.dumps(config))
            if self.plan.get('frame_task_name') in ('csv-record','ttl-cache'):
                plugins=self.plan.get('coding_plugins',[])
                recipe=str(Path(__file__).resolve().parents[2]/'recipes/coding_stable_tools.lua')
                if plugins not in ([],[recipe]):raise ValueError('unsupported stable-task policy selection')
                for index,plugin in enumerate(plugins):
                    at=args.index('--entrypoint');args[at:at]=['--mount',f'type=bind,src={plugin},dst=/catalog-{index}.lua,readonly']
                    at=args.index('-p');args[at:at]=['--plugin',f'/catalog-{index}.lua']
        at=args.index('--entrypoint');args[at:at]=['--env','HRNS_EVAL_INFERENCE_TIMEOUT_MS=190000']
        if self.client=='claude':
            keys=[i for i,value in enumerate(args) if value.startswith('ANTHROPIC_API_KEY=')]
            if len(keys)!=1:raise ValueError('exactly one scoped Messages capability required')
            args[keys[0]]='ANTHROPIC_API_KEY='+token
            path=self.directory/'requested-model-policy.json';policy=json.loads(path.read_text())
            policy.pop('external_inference',None);policy['inference_route']='parent_owned'
            path.write_text(json.dumps(policy,indent=2)+'\n')
        for option in ['--memory=1024m', '--memory-swap=1024m', '--pids-limit=128', '--cpus=1', '--read-only']:
            key=option.split('=',1)[0]
            values=[arg for arg in args if arg.split('=',1)[0]==key]
            if values!=[option]:raise ValueError('frame candidate resource option differs: '+key)
        bundle=rendered_bundle(config,self.directory,self.client,token)
        if self.plan.get('frame_task_name') in ('csv-record','ttl-cache'):
            bundle['stable_policy_plugins']=[dict(path=path,sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest()) for path in self.plan.get('coding_plugins',[])]
        bundle['task_identity']=dict(name=self.plan.get('frame_task_name','frame-repair'),prompt_sha256=hashlib.sha256(self.prompt.encode()).hexdigest())
        bundle['transport_policy']=dict(parent_timeout_secs=180,relay_timeout_secs=185,loopback_request_timeout_ms=190000,loopback_idle_timeout_ms=195000)
        if not self.plan.get('frame_capture_only',False):
            require_registered_bundle(self.plan.get('frame_expected_bundle'),bundle)
        (self.directory/'effective-frame-frontend.json').write_text(json.dumps(bundle,indent=2)+'\n')
        return config,args

    def run(self, token, **options):
        if self.plan.get('frame_capture_only',False):
            raise ValueError('capture-only frontend cannot create a candidate')
        result=super().run(token,**options)
        from baseline_probe import events
        raw=(self.directory/'candidate.stdout').read_bytes();rows=events(raw)
        if self.client=='hrns':
            done=[r['event'] for r in rows if r.get('event',{}).get('type')=='done']
            result['events']=dict(turn_completed=bool(done) and done[-1].get('status')=='completed',
                final_text=done[-1].get('text') if done else None)
        elif self.client=='claude':
            final=[r for r in rows if r.get('type')=='result']
            completed=len(final)==1 and final[0].get('is_error') is False
            result['events']=dict(turn_completed=completed,completed=completed,
                final_text=final[0].get('result') if len(final)==1 else None)
        elif self.client=='pi':
            # The reused probe's flag assumes exactly three tools; this task has five.
            result['events'].pop('all_tools_succeeded',None)
        elif self.client=='opencode':
            from probe_linux_opencode import native_completion
            result['events']['turn_completed']=native_completion(raw)
        return result


class Codex(FrozenLaunch,CodexBase):client='codex'
class Pi(FrozenLaunch,DelegatedPi):client='pi'
class OpenCode(FrozenLaunch,DelegatedOpenCode):client='opencode'
class Hrns(FrozenLaunch,HrnsBase):client='hrns'
class Claude(FrozenLaunch,ClaudeBase):client='claude'
TYPES=dict(codex=Codex,pi=Pi,opencode=OpenCode,hrns=Hrns,claude=Claude)


def create(runtime_plan, client, workspace, directory, deadline, *, expected_bundle=None, capture_only=False, task_name="frame-repair"):
    prompt=prompt_for(task_name)
    if client not in CLIENTS or type(capture_only) is not bool:
        raise ValueError('explicit frame client and capture selection required')
    plan=dict(runtime_plan,model=MODEL['model'],reasoning_effort=MODEL['effort'],
        codex_reasoning_summary='none',reasoning_summary=None,verbosity=None,
        disable_native_shell=True,pi_reasoning_summary=None,pi_disable_retries=True,
        opencode_allowed_tools=['read','write','edit','shell'],opencode_disable_retries=True,
        opencode_model_limits=dict(context=200000,output=LIMITS['max_output_tokens']),
        frame_capture_only=capture_only,frame_expected_bundle=expected_bundle,frame_task_name=task_name)
    cell=dict(frontend=client,max_requests=LIMITS['requests'],max_output=LIMITS['max_output_tokens'],
        context_window=200000,command_wall=LIMITS['command_wall_secs'],
        candidate_memory_mib=LIMITS['candidate_memory_mib'],candidate_pids=LIMITS['candidate_pids'],
        allowed_tools=['read','write','exec'],max_turns=LIMITS['requests'],model=MODEL['model'],
        effort=MODEL['effort'],thinking=MODEL['thinking'],max_output_tokens=LIMITS['max_output_tokens'])
    return TYPES[client](plan,cell,workspace,Path(directory),deadline,prompt=prompt)
