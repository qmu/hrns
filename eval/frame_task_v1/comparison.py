"""Prospective five-client frame comparison contract; no inference/credential access.

This module validates/aggregates a future registration. It is not a live runner.
"""
import hashlib
import os
import json
import re
import io
import subprocess
import tarfile
from pathlib import Path

CLIENTS = ('pi', 'codex', 'hrns', 'claude', 'opencode')
PROFILES = dict(pi='pi-anthropic-text-v1', codex='codex-anthropic-text-mcp-v1',
                hrns='hrns-strict-v1', claude='claude-messages-v1', opencode='opencode-anthropic-text-v1')
LIMITS = dict(requests=8, input_token_bound=65536, max_output_tokens=4096,
              max_tokens=557056, provider_timeout_secs=180, cell_wall_secs=600,
              command_cap=4, command_wall_secs=20, command_output_bytes=65536,
              candidate_memory_mib=1024, candidate_pids=128, candidate_cpus=1,
              workspace_mib=32, workspace_inodes=4096)
MODEL = dict(model='claude-sonnet-4-6', effort='high', thinking='disabled')
MARKER = 'FRAME_REPAIR_VERIFIED'


def stable_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def design(task_name="frame-repair"):
    from .task_registry import selected
    oracle,_,marker=selected(task_name)
    seed,task=oracle.seed,oracle.task
    value=dict(kind={'frame-repair':'native_frame_comparison_v1','journal-repair':'native_journal_comparison_v1','graph-build':'native_graph_comparison_v1','csv-record':'native_stable_csv_comparison_v1','ttl-cache':'native_stable_cache_comparison_v1'}[task_name], status='prospective_design', attempts_per_client=1,
        order=list(CLIENTS), model=dict(MODEL), limits=dict(LIMITS), profiles=dict(PROFILES),
        task_name=task_name, task_sha256=stable_hash(task()), seed_sha256=stable_hash(seed()),
        minimum_final_source_tests=5, completion_marker=marker,
        budget=dict(campaign_requests=40, campaign_token_threshold=2785280,
            reservation_per_request=69632, uniform_accounting_usd_per_million=15,
            assumed_bound_accounting_equivalent_usd=41.7792, financial_hard_cap=False,
            input_bound_is_assumption=True),
        stop_policy='stop_campaign_on_unknown_usage_or_cleanup_or_identity_failure',
        retry_policy='one_attempt_no_replacement_no_replenishment',
        track='configured_native_clients_common_isolated_commands',
        exposure='public_development_family_not_holdout',
        scoring='acceptance_first_ratios_only_between_equally_accepted_cells_no_general_rank')
    if task_name=='graph-build':
        from graph_task_v1.oracle import REPORT_POLICY
        value.update(minimum_final_source_tests=1,report_policy=REPORT_POLICY)
    if task_name in ('csv-record','ttl-cache'):
        value.update(minimum_final_source_tests=2,report_policy='native_end_and_brief_report_v1')
    return value


def validate_design(plan):
    expected = design(plan.get("task_name","frame-repair"))
    if plan.get('status') not in ('prospective_design','registered_finite_trial'):raise ValueError('invalid registration status')
    for field in expected:
        if field=='status':continue
        if field not in plan:raise ValueError('comparison contract missing: '+field)
        # JSON bool/int equality must not silently turn 1 into true or vice versa.
        if json.dumps(plan.get(field), sort_keys=True) != json.dumps(expected[field], sort_keys=True):
            raise ValueError('comparison contract changed: ' + field)
    return True


def runtime_tree_hash(directory):
    directory=Path(directory).resolve(strict=True)
    if not directory.is_dir():raise ValueError('runtime tree directory required')
    entries={}
    for path in sorted(directory.rglob('*')):
        name=path.relative_to(directory).as_posix()
        if path.is_symlink():
            if not path.resolve(strict=True).is_relative_to(directory):raise ValueError('runtime symlink escapes frozen tree')
            entries[name]={'symlink':os.readlink(path)}
        elif path.is_file():entries[name]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    if not entries:raise ValueError('empty runtime tree')
    return stable_hash(entries)


def verify_files(plan, root):
    """Require explicit source/runtime/launch hashes before a future launch.

    Files named here are reviewed registration inputs, never inferred from old
    qualification output. Empty/missing maps cannot count as a frozen registration.
    """
    validate_design(plan)
    if plan['status']!='registered_finite_trial':raise ValueError('prospective design is not registered')
    root = Path(root).resolve()
    for category in ('sources', 'runtimes'):
        entries = plan.get(category)
        if not isinstance(entries, dict) or not entries:
            raise ValueError('missing frozen ' + category)
        for name, expected in entries.items():
            if not isinstance(name, str) or not isinstance(expected, str) or len(expected) != 64:
                raise ValueError('invalid frozen file record')
            path = Path(name)
            if category == 'sources':
                if path.is_absolute() or '..' in path.parts:
                    raise ValueError('source path must stay in repository')
                path = root / path
            elif not path.is_absolute():
                raise ValueError('runtime path must be absolute')
            if (category=='sources' and not path.resolve().is_relative_to(root)) or not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError('frozen file mismatch: ' + name)
    bundles = plan.get('frontend_bundles')
    if not isinstance(bundles, dict) or set(bundles) != set(CLIENTS):
        raise ValueError('all five rendered frontend bundles required')
    from effective_frontend import FILES
    sha=lambda value:isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value) is not None
    from .frontends import prompt_for
    task_identity=dict(name=plan['task_name'],prompt_sha256=hashlib.sha256(prompt_for(plan['task_name']).encode()).hexdigest())
    for client, bundle in bundles.items():
        if not isinstance(bundle,dict):raise ValueError('invalid rendered frontend bundle')
        files=bundle.get('files')
        if plan['task_name'] in ('journal-repair','graph-build','csv-record','ttl-cache') and bundle.get('task_identity')!=task_identity:raise ValueError('repair launch task identity differs')
        required=set(FILES[client]);allowed=required | ({'pi-settings.json'} if client=='pi' else set())
        if (bundle.get('kind') != 'rendered_frontend_v1' or bundle.get('client') != client
                or not isinstance(files,dict) or not required<=set(files)<=allowed
                or not all(sha(value) for value in files.values())
                or not sha(bundle.get('configuration_sha256'))):
            raise ValueError('invalid rendered frontend bundle')
    # Refuse to call a draft registration executable. A future runner must be a
    # source-hashed repository file, not a self-reported implementation_complete flag.
    if plan['task_name']=='journal-repair':
        required={'eval/frame_task_v1/'+name+'.py' for name in ['live','comparison','frontends','parent','accounting','task_registry']}
        required.update({'eval/journal_task_v1/oracle.py','eval/journal_task_v1/qualify.py'})
        from journal_task_v1.oracle import BASE
        required.update('eval/journal_task_v1/seed/'+p.relative_to(BASE/'seed').as_posix() for p in (BASE/'seed').rglob('*') if p.is_file())
        if not required<=set(plan['sources']):raise ValueError('journal controller/task sources not frozen')
    if plan['task_name']=='graph-build':
        required={'eval/frame_task_v1/'+name+'.py' for name in ['live','comparison','frontends','parent','accounting','task_registry']}
        required.update({'eval/graph_task_v1/'+name+'.py' for name in ['__init__','oracle','contract']})
        required.update({'eval/coding_tasks_v2.py','eval/qualify_coding_tasks_v2.py','eval/qualify_coding_tasks_v1.py'})
        if not required<=set(plan['sources']):raise ValueError('graph controller/task sources not frozen')
    if plan['task_name'] in ('csv-record','ttl-cache'):
        required={'eval/frame_task_v1/'+name+'.py' for name in ['live','comparison','frontends','parent','accounting','task_registry']}
        required.update({'eval/stable_tasks_v1/'+name for name in ['__init__.py','tasks.py','qualify.py','contract.py','csv_record.rs','ttl_cache.rs']})
        required.add('eval/qualify_coding_tasks_v1.py')
        if not required<=set(plan['sources']):raise ValueError('stable task/controller sources not frozen')
    if 'execution_scope' in plan:
        scope=plan['execution_scope']
        if (not isinstance(scope,dict) or set(scope)!={'kind','client'}
            or scope['kind']!='independent_cell_v1' or scope['client'] not in CLIENTS):
            raise ValueError('invalid independent cell scope')
        if 'eval/frame_task_v1/single.py' not in plan['sources']:
            raise ValueError('independent cell runner not frozen')
    entrypoint = 'eval/frame_task_v1/live.py'
    if entrypoint not in plan['sources']:
        raise ValueError('live runner not frozen; design is not executable registration')
    runtime=plan.get('runtime_plan')
    required={'docker','helper_image','rust_image','hrns','codex','codex_rg','codex_catalog','claude','opencode','pi_modules'}
    if plan['task_name'] in ('csv-record','ttl-cache'):
        required=required|({'coding_plugins'} if isinstance(runtime,dict) and 'coding_plugins' in runtime else set())
    if not isinstance(runtime,dict) or set(runtime)!=required:raise ValueError('complete runtime launch inputs required')
    if plan['task_name'] in ('csv-record','ttl-cache'):
        recipe=str(root/'recipes/coding_stable_tools.lua')
        plugins=runtime.get('coding_plugins',[])
        if plugins not in ([],[recipe]):raise ValueError('stable task policy selection changed')
        expected=[dict(path=p,sha256=hashlib.sha256(Path(p).read_bytes()).hexdigest()) for p in plugins]
        if plan['frontend_bundles']['hrns'].get('stable_policy_plugins')!=expected:raise ValueError('stable policy bundle changed')
        for path in plugins:
            if str(Path(path).relative_to(root)) not in plan['sources'] or path not in plan['runtimes']:
                raise ValueError('stable recipe not frozen in sources and runtime inputs')
    for name in ['docker','hrns','codex','codex_rg','codex_catalog','claude','opencode']:
        if not isinstance(runtime[name],str) or str(Path(runtime[name]).resolve()) not in plan['runtimes']:
            raise ValueError('launch executable/config not frozen: '+name)
    parent=plan.get('parent')
    if not isinstance(parent,str) or parent not in plan['runtimes']:raise ValueError('parent executable not frozen')
    for name in ['helper_image','rust_image']:
        if not isinstance(runtime[name],str) or re.fullmatch('sha256:[0-9a-f]{64}',runtime[name]) is None:raise ValueError('pinned image required')
    if plan.get('pi_modules_tree_sha256')!=runtime_tree_hash(runtime['pi_modules']):raise ValueError('Pi runtime closure changed')
    output=plan.get('output')
    if not isinstance(output,str) or Path(output).is_absolute() or '..' in Path(output).parts or not (root/output).resolve().is_relative_to(root/'eval/evidence'):
        raise ValueError('new registered output must stay in repository evidence')
    return True


def verify_pushed(plan_path, root):
    """A local commit alone is insufficient: compare registered bytes to upstream."""
    root=Path(root).resolve();plan_path=Path(plan_path).resolve()
    if not plan_path.is_relative_to(root):raise ValueError('plan must be in repository')
    plan=json.loads(plan_path.read_text());verify_files(plan,root)
    entries=dict(plan['sources']);entries[plan_path.relative_to(root).as_posix()]=hashlib.sha256(plan_path.read_bytes()).hexdigest()
    raw=subprocess.check_output(['git','archive','--format=tar','@{upstream}','--',*entries],cwd=root,timeout=30)
    if len(raw)>64*1024*1024:raise ValueError('registration source archive exceeds bound')
    with tarfile.open(fileobj=io.BytesIO(raw)) as tree:
        for name, expected in entries.items():
            try:member=tree.getmember(name)
            except KeyError as error:raise ValueError('registration not pushed: '+name) from error
            if not member.isfile() or hashlib.sha256(tree.extractfile(member).read()).hexdigest()!=expected:
                raise ValueError('pushed registration differs: '+name)
    return plan


def classify(record, marker=MARKER):
    """Independent functional result, native closure, usage and cleanup are separate."""
    if isinstance(record,dict) and record.get('task_name') in ('csv-record','ttl-cache'):
        from stable_tasks_v1.contract import assess
        return assess(record)['status']
    if marker is None:
        from graph_task_v1.contract import assess
        return assess(record)['status']
    if not isinstance(record,dict):return 'inconclusive'
    budget = record.get('budget', {})
    if not isinstance(budget,dict):return 'inconclusive'
    known = (type(budget.get('requests')) is int and 1 <= budget['requests'] <= LIMITS['requests']
             and type(budget.get('tokens')) is int and 0 <= budget['tokens'] <= LIMITS['max_tokens']
             and budget.get('estimated') is False and budget.get('halted') is False
             and type(record.get('settlements')) is int and record['settlements'] == budget['requests'])
    clean = all(record.get(key) is True for key in ('cleanup_confirmed', 'runtime_unchanged',
                'frontend_bundle_matches', 'model_identity_matches', 'relay_parent_counts_match',
                'parent_policy_matches', 'client_usage_reconciles'))
    if not known or not clean:
        return 'inconclusive'
    checks = record.get('final_source_test_counts', [])
    local_check = (isinstance(checks, list) and any(type(n) is int and n >= 5 for n in checks))
    accepted = (record.get('independent_grade_accepted') is True and local_check
                and record.get('public_inputs_preserved') is True
                and record.get('native_completed') is True
                and isinstance(record.get('final_text'),str) and record['final_text'].strip() == marker
                and type(record.get('candidate_exit_code')) is int and record['candidate_exit_code'] == 0
                and all(record.get(k) is False for k in ('timed_out', 'oom_killed', 'output_truncated')))
    return 'accepted' if accepted else 'rejected'


def summarize(records, marker=MARKER):
    """Retain failed costs; never compute savings from incomplete scheduled work."""
    if not isinstance(records, list) or len(records) > len(CLIENTS):
        raise ValueError('invalid number of scheduled cells')
    rows, stopped = [], False
    for index, record in enumerate(records):
        if record.get('client') != CLIENTS[index] or stopped:
            raise ValueError('order changed, duplicate attempt or campaign continued after stop')
        status = classify(record,marker)
        rows.append(dict(client=CLIENTS[index], status=status, budget=record.get('budget', {})))
        stopped = status == 'inconclusive'
    for client in CLIENTS[len(records):]:
        rows.append(dict(client=client, status='unexercised', reason='campaign_stopped' if stopped else 'not_run'))
    comparisons = []
    hrns = next(row for row in rows if row['client'] == 'hrns')
    for peer in rows:
        if peer['client'] == 'hrns':continue
        equally_accepted = hrns['status'] == peer['status'] == 'accepted'
        pair = dict(peer=peer['client'], equally_accepted=equally_accepted)
        if equally_accepted and peer['budget']['tokens'] > 0:
            pair['hrns_to_peer_tokens'] = hrns['budget']['tokens'] / peer['budget']['tokens']
        comparisons.append(pair)
    return dict(rows=rows, comparisons=comparisons, campaign_stopped=stopped,
                general_rank_established=False, financial_hard_cap=False)
