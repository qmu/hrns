"""Frozen finite four-client coding registration. No inference in prepare/check.
The v2 repeated plan stays non-executable; native v3 uses registered_native_campaign.
"""
import argparse,hashlib,json,platform,subprocess,sys,tarfile
from datetime import datetime,timezone
from pathlib import Path
from provider_pause import observe
from selected_parent_connection import capture as capture_connection,auth_directory
from probe_clients import runtime_digest
from qualify_four_client_openai_cell import configuration
from run_coding_comparison_v1 import ROOT,render_coding_frontend
from frame_task_v1.task_registry import selected,comparison_profile
from four_client_acceptance import contract

TASKS=('frame-repair','journal-repair','graph-build','csv-record','ttl-cache')
CLIENTS=('hrns','pi','opencode','codex')
RUNTIMES=('docker','mac_hrns','hrns','pi_modules','opencode','codex','codex_rg','codex_catalog')
PRICES=dict.fromkeys(('input','cached','cache_write','cache_write_12h','output'),1650000)
PER_RUN=dict(requests=64,tokens=2000000,micro_usd=5000000)
CAMPAIGN=dict(requests=3840,tokens=120000000,micro_usd=300000000)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def order():
    rows=[]
    for repeat in range(3):
        for index,task in enumerate(TASKS):
            rotation=(index+repeat)%4
            rows.extend(dict(task=task,client=c,repeat=repeat+1) for c in CLIENTS[rotation:]+CLIENTS[:rotation])
    return rows

def source_paths():
    names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    extensions={'.py','.rs','.lua','.js','.mjs','.cjs','.ts','.json','.toml','.lock','.txt','.md','.sh'}
    return sorted(n for n in names if n and not n.startswith('eval/evidence/') and
        (n in ('AGENTS.md','Cargo.toml','Cargo.lock','build.rs','help.txt','LICENSE') or
         n.startswith(('src/','lua/','recipes/','control/','eval/')) and Path(n).suffix in extensions))

def task_inputs(tasks=TASKS):
    values={}
    for name in tasks:
        oracle,_,_=selected(name)
        values[name]=dict(acceptance=contract(name,64,2000000),profile=comparison_profile(name),
            seed_sha256={p:hashlib.sha256(text.encode()).hexdigest() for p,text in oracle.seed().items()})
    return values

NATIVE_KIND='four_client_native_v3'
NATIVE_REPEATED_KIND='four_client_native_repeated_v4'
PROTOCOL_KIND='four_client_native_protocol_v5'
NATIVE_KINDS={NATIVE_KIND,NATIVE_REPEATED_KIND,PROTOCOL_KIND}
EXPLICIT_KINDS={NATIVE_REPEATED_KIND,PROTOCOL_KIND}

def protocol_order():
    rows=order()
    rows=[dict(row,task=row['task']+'-protocol-v2') for row in rows if row['repeat']==1]
    prefix=[row for row in rows if row['task']=='ttl-cache-protocol-v2']
    return prefix+[row for row in rows if row not in prefix]

def protocol_settings():
    from coding_protocol_v2 import PROMPT
    from grading_transport import VOLUME
    return dict(prompt=PROMPT,grading_transport=VOLUME)

def tasks_for(kind):
    return tuple(name+'-protocol-v2' for name in TASKS) if kind==PROTOCOL_KIND else TASKS

def policy_directory(kind, supplied=None):
    if supplied is not None:
        if kind not in EXPLICIT_KINDS:raise ValueError('explicit policy belongs to native repeated registration')
        path=(ROOT/supplied).resolve()
        path.relative_to(ROOT/'eval/evidence')
        return path
    return ROOT/('eval/evidence/common-openai-parent-policy-native-v3-20261116' if kind in NATIVE_KINDS else 'eval/evidence/common-openai-parent-policy-20261116')

def native_order():return [dict(task='ttl-cache',client=c,repeat=1) for c in CLIENTS]

def native_repeated_order():
    prefix=native_order()
    return prefix+[row for row in order() if row not in prefix]

def settings(kind):
    if kind==PROTOCOL_KIND:return protocol_order(),dict(requests=1280,tokens=40000000,micro_usd=100000000)
    if kind==NATIVE_REPEATED_KIND:return native_repeated_order(),CAMPAIGN
    if kind==NATIVE_KIND:return native_order(),dict(requests=256,tokens=8000000,micro_usd=20000000)
    if kind=='four_client_repeated_v2':return order(),CAMPAIGN
    raise ValueError('unknown registration kind')

def prepare(output,*,kind='four_client_repeated_v2',build_record=None,parent_policy=None,selected_connection=False):
    if type(selected_connection) is not bool or (selected_connection and kind not in EXPLICIT_KINDS):raise ValueError("selected connection requires repeated native registration")
    binding=capture_connection() if selected_connection else None
    schedule,ceiling=settings(kind)
    if kind in EXPLICIT_KINDS:
        if build_record is None or parent_policy is None:raise ValueError('explicit build record and parent policy required')
        build_record=Path(build_record).resolve();build_record.relative_to(ROOT/'eval/evidence')
        policy_root=policy_directory(kind,parent_policy)
    elif build_record is not None or parent_policy is not None:raise ValueError('legacy registration overrides refused')
    output=Path(output).resolve();output.relative_to(ROOT);output.mkdir(mode=0o700)
    previous,_=configuration(build_record) if build_record is not None else configuration()
    plan={k:previous[k] for k in RUNTIMES}
    plan.update(kind=kind,status='prepared_finite_trial',model='gpt-6-luna',
        reasoning_effort='low',codex_reasoning_summary='auto',input_bound=1050000,reservation_output=128000,
        max_output=4096,wall=300,client_request_limit=64,native_request_limit=64,bind_tested_source=True,
        prices=PRICES,per_run=PER_RUN,campaign=ceiling,order=schedule,task_inputs=task_inputs(tasks_for(kind)))
    if kind in EXPLICIT_KINDS:
        plan.update(qualification_prefix=4,hrns_build_record=str(build_record.relative_to(ROOT)),
            parent_policy_directory=str(policy_root.relative_to(ROOT)))
    if kind==PROTOCOL_KIND:plan.update(protocol_settings())
    plan['rust_image']=comparison_profile(TASKS[0])['rust_image'];plan['helper_image']=previous['helper_image']
    policy_root=policy_directory(kind,plan.get('parent_policy_directory'))
    captured=json.loads((policy_root/'result.json').read_text())
    if not captured['qualified'] or sha(plan['mac_hrns'])!=captured['binary_sha256']:raise ValueError('qualified parent changed')
    plan['native_parent_policies']=json.loads((policy_root/'parent-policies.json').read_text())
    plan['inputs_sha256']={str(p.relative_to(ROOT)):sha(p) for p in [policy_root/'result.json',policy_root/'parent-policies.json']}
    if build_record is not None:plan['inputs_sha256'][str(build_record.relative_to(ROOT))]=sha(build_record)
    render=output/'launch-render';render.mkdir()
    plan['expected_frontend_bundles']={client:render_coding_frontend(plan,client,render/client) for client in CLIENTS}
    paths=source_paths()
    required={'eval/registered_four_client_comparison.py','eval/common_cell_acceptance.py','eval/provider_pause.py'}
    if binding is not None:required.add('eval/selected_parent_connection.py')
    if not required<=set(paths):raise ValueError('registration code must be committed before preparation')
    plan['sources_sha256']={p:sha(ROOT/p) for p in paths}
    plan['runtime_sha256']={k:runtime_digest(Path(plan[k])) for k in RUNTIMES}
    plan['images']={}
    for key in ('helper_image','rust_image'):
        actual=subprocess.check_output([plan['docker'],'image','inspect','--format','{{.Id}}',plan[key]],timeout=15,text=True).strip()
        if actual!=plan[key]:raise ValueError('image identity differs')
        plan['images'][key]=actual
    if binding is not None:plan['parent_connection']=binding
    pause=observe(auth_directory(binding) if binding is not None else Path.home()/'.local/share/hrns-control/auth')
    plan.update(created_at=datetime.now(timezone.utc).isoformat(),source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        platform=platform.platform(),python=sys.version,execution_hold=pause['blocked'],hold_observation=pause,
        price_basis='frozen_uniform_20261114_equivalent_not_current_quote_or_invoice',
        model_identity_scope='same_requested_and_reported_selector_not_independent_snapshot_attestation',
        limitations=[('public development family, single trial per client; qualification only' if kind==NATIVE_KIND else ('public development families, one repetition only; no historical pooling' if kind==PROTOCOL_KIND else 'public development families, three repetitions only')),'configured restricted-MCP Codex, not default Codex',
            'native prompts/tools/internal context policies differ within common sandbox and model allowance',
            'Rust soft estimates plus outer full-envelope reservations; requested output is not backend wire cap',
            'no persistence, scaling, browser or broad nine-axis ranking follows'])
    write(output/'plan.json',plan)
    return plan

def verify(plan_path,*,pushed=True):
    path=Path(plan_path).resolve();name=str(path.relative_to(ROOT));plan=json.loads(path.read_bytes())
    if plan.get('status')!='prepared_finite_trial':raise ValueError('not registered')
    schedule,ceiling=settings(plan.get('kind'))
    for key,value in dict(model='gpt-6-luna',reasoning_effort='low',codex_reasoning_summary='auto',input_bound=1050000,
        reservation_output=128000,max_output=4096,wall=300,client_request_limit=64,native_request_limit=64,bind_tested_source=True,
        prices=PRICES,per_run=PER_RUN,campaign=ceiling,order=schedule,task_inputs=task_inputs(tasks_for(plan['kind'])),platform=platform.platform(),python=sys.version).items():
        if json.dumps(plan.get(key),sort_keys=True)!=json.dumps(value,sort_keys=True):raise ValueError('frozen setting differs: '+key)
    if plan['kind']==PROTOCOL_KIND:
        for key,value in protocol_settings().items():
            if plan.get(key)!=value:raise ValueError('frozen protocol setting differs: '+key)
    elif 'prompt' in plan:raise ValueError('unregistered prompt override')
    if type(plan.get('execution_hold')) is not bool:raise ValueError('explicit hold required')
    if plan['kind'] in EXPLICIT_KINDS:
        if type(plan.get('qualification_prefix')) is not int or plan['qualification_prefix']!=4:
            raise ValueError('fixed four-cell qualification prefix required')
    elif 'qualification_prefix' in plan:raise ValueError('unregistered qualification override')
    if set(plan.get('sources_sha256',{}))!=set(source_paths()) or set(plan.get('runtime_sha256',{}))!=set(RUNTIMES):raise ValueError('missing frozen identities')
    if set(plan.get('expected_frontend_bundles',{}))!=set(CLIENTS):raise ValueError('missing frontend profiles')
    policy_root=policy_directory(plan['kind'],plan.get('parent_policy_directory'))
    if plan['kind'] in EXPLICIT_KINDS:
        relative=plan.get('hrns_build_record')
        if not isinstance(relative,str) or not isinstance(plan.get('parent_policy_directory'),str):raise ValueError('explicit build/policy identity required')
        build_path=(ROOT/relative).resolve();build_path.relative_to(ROOT/'eval/evidence')
        build=json.loads(build_path.read_text())
        if (plan['inputs_sha256'].get(relative)!=sha(build_path) or build.get('passed') is not True
            or build.get('binary')!=plan['hrns'] or build.get('binary_sha256')!=plan['runtime_sha256']['hrns']):
            raise ValueError('registered Linux build identity differs')
    elif 'hrns_build_record' in plan or 'parent_policy_directory' in plan:raise ValueError('unregistered build/policy override')
    if plan.get('native_parent_policies')!=json.loads((policy_root/'parent-policies.json').read_text()):raise ValueError('parent policy differs')
    for key in ('rust_image','helper_image'):
        if plan.get('images',{}).get(key)!=plan.get(key):raise ValueError('image identity differs')
        actual=subprocess.check_output([plan['docker'],'image','inspect','--format','{{.Id}}',plan[key]],timeout=15,text=True).strip()
        if actual!=plan[key]:raise ValueError('local image differs')
    for key in ('coding_plugin','coding_plugins','coding_efforts','qualification_empty_auth','grading_transport'):
        if key in plan and not (key=='grading_transport' and plan['kind']==PROTOCOL_KIND):raise ValueError('unregistered runtime override')
    expected={**plan['sources_sha256'],**plan['inputs_sha256'],name:sha(path)}
    for source,digest in expected.items():
        candidate=Path(source)
        if candidate.is_absolute() or '..' in candidate.parts or sha(ROOT/candidate)!=digest:raise ValueError('source/input changed')
    for key,digest in plan['runtime_sha256'].items():
        if runtime_digest(Path(plan[key]))!=digest:raise ValueError('runtime changed: '+key)
    if pushed:
        process=subprocess.Popen(['git','archive','@{upstream}','--',*expected],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        found=set();total=0
        try:
            with tarfile.open(fileobj=process.stdout,mode='r|') as archive:
                for member in archive:
                    if member.name not in expected:continue
                    total+=member.size
                    if not member.isfile() or total>64*1024*1024:raise ValueError('pushed source archive bound')
                    if hashlib.sha256(archive.extractfile(member).read()).hexdigest()!=expected[member.name]:raise ValueError('pushed bytes differ')
                    found.add(member.name)
            if process.wait(timeout=30)!=0 or found!=set(expected):raise ValueError('registration not fully pushed')
        finally:
            if process.poll() is None:process.kill();process.wait()
            process.stdout.close();process.stderr.close()
    binding=plan.get('parent_connection')
    if 'parent_connection' in plan and (plan['kind'] not in EXPLICIT_KINDS or binding is None):raise ValueError('invalid registered connection binding')
    current=observe(auth_directory(binding) if binding is not None else Path.home()/'.local/share/hrns-control/auth')
    return plan,dict(frozen_inputs_verified=True,planned_trials=len(plan['order']),execution_allowed=False,live_runner_qualified=False,
        registration_gates_clear=not plan['execution_hold'] and not current['blocked'],
        held_at_registration=plan['execution_hold'],current_provider_pause=current,external_model_requests=0)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True);group.add_argument('--prepare',type=Path);group.add_argument('--check',type=Path)
    args=parser.parse_args()
    if args.prepare:
        p=prepare(args.prepare);print(json.dumps(dict(planned_trials=len(p['order']),execution_hold=p['execution_hold'],external_model_requests=0)))
    else:print(json.dumps(verify(args.check)[1]))
