"""Memory-specific fixed registration contract; no inference or credential reads."""
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
from .oracle import task

ROOT=Path(__file__).resolve().parents[2]
LIMITS=dict(requests=8,input_token_bound=65536,max_output_tokens=4096,max_tokens=557056,
            provider_timeout_secs=180,candidate_wall_secs=600,command_cap=0,workspace_mib=32,
            workspace_inodes=4096,session_mib=16,candidate_memory_mib=1024,candidate_pids=128,candidate_cpus=1)
REQUIRED={'eval/native_memory_task_v1/'+n+'.py' for n in ['live','workflow','registration','oracle','grade']}
REQUIRED.update({'eval/frame_task_v1/parent.py','eval/frame_task_v1/accounting.py','eval/native_messages_command_relay.py',
                 'eval/fixtures/hrns_loopback_fixture.cjs','eval/frontend_memory.py','eval/container_worker.py','examples/goal.lua'})


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def design():
    return dict(qualified_linux_binary_sha256='41abaaf959286e7830f1e330325ea49b52b9c7c35e79e7b1a83df96393ec15cc',kind='native_memory_quality_pilot_v1',status='registered_finite_trial',client='hrns',attempts=1,
        task=task(),limits=dict(LIMITS),model=dict(model='claude-sonnet-4-6',effort='high',thinking='disabled'),
        retry_policy='one_attempt_no_rescue_no_replacement_no_replenishment',
        scope='one_exposed_development_case_no_comparative_rank',
        budget=dict(uniform_usd_per_million=15,assumed_token_equivalent_usd=8.35584,financial_hard_cap=False,input_bound_is_assumption=True))


def verify_files(plan,root=ROOT):
    return verify_contract(plan,root,design(),REQUIRED)


def verify_contract(plan,root,contract,required):
    root=Path(root).resolve()
    if set(plan)!=set(contract)|{'parent','runtime_plan','runtimes','sources','artifact','output','notes'}:raise ValueError('unsupported registration fields')
    for k,v in contract.items():
        if json.dumps(plan.get(k),sort_keys=True)!=json.dumps(v,sort_keys=True):raise ValueError('memory registration contract changed: '+k)
    from frame_task_v1.parent import policy
    selected=dict(model='claude-sonnet-4-6',effort='high',anthropic_thinking='disabled',
        max_requests=8,max_tokens=557056,max_output_tokens=4096,input_token_bound=65536,timeout=180)
    if policy('hrns')!=selected:raise ValueError('parent grant differs from memory contract')
    if not required<=set(plan.get('sources',{})):raise ValueError('memory controller sources not frozen')
    for category in ('sources','runtimes'):
        records=plan.get(category)
        if not isinstance(records,dict) or not records:raise ValueError('missing frozen inputs')
        for name,digest in records.items():
            p=Path(name)
            if not isinstance(digest,str) or re.fullmatch('[0-9a-f]{64}',digest) is None:raise ValueError('invalid digest')
            if category=='sources':
                if p.is_absolute() or '..' in p.parts:raise ValueError('source escape')
                p=root/p
                if not p.resolve().is_relative_to(root):raise ValueError('source escape')
            elif not p.is_absolute():raise ValueError('absolute runtime required')
            if p.is_symlink() or not p.is_file() or sha(p)!=digest:raise ValueError('frozen input mismatch: '+name)
    runtime=plan.get('runtime_plan',{})
    if set(runtime)!={'docker','helper_image','rust_image','hrns'}:raise ValueError('unexpected runtime fields')
    for k in ('helper_image','rust_image'):
        if re.fullmatch('sha256:[0-9a-f]{64}',runtime[k]) is None:raise ValueError('pinned image required')
    for p in (plan.get('parent'),runtime['docker'],runtime['hrns']):
        if p not in plan['runtimes']:raise ValueError('executable not frozen')
    artifact=plan.get('artifact',{})
    if artifact.get('binary')!=runtime['hrns'] or artifact.get('binary_sha256')!=plan['runtimes'][runtime['hrns']] or artifact.get('passed') is not True or artifact.get('binary_sha256')!=plan['qualified_linux_binary_sha256']:
        raise ValueError('artifact identity mismatch')
    output=plan.get('output');p=Path(output) if isinstance(output,str) else Path('/')
    if p.is_absolute() or '..' in p.parts or not (root/p).resolve().is_relative_to(root/'eval/evidence'):raise ValueError('exclusive output must stay in evidence')
    return True


def verify_pushed(path,root=ROOT):
    return verify_pushed_contract(path,root,verify_files)


def verify_pushed_contract(path,root,verifier):
    original=Path(path);path=original.resolve();root=Path(root).resolve()
    if not path.is_relative_to(root) or original.is_symlink():raise ValueError('repository registration required')
    plan=json.loads(path.read_bytes());verifier(plan,root)
    entries=dict(plan['sources']);entries[str(path.relative_to(root))]=sha(path)
    raw=subprocess.check_output(['git','archive','--format=tar','@{upstream}','--',*entries],cwd=root,timeout=30)
    if len(raw)>64*1024*1024:raise ValueError('source archive bound')
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for name,digest in entries.items():
            try:item=archive.getmember(name)
            except KeyError as error:raise ValueError('registration not pushed') from error
            if not item.isfile() or hashlib.sha256(archive.extractfile(item).read()).hexdigest()!=digest:raise ValueError('pushed bytes differ')
    return plan
