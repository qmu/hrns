"""Project retained common-cell evidence into prospective acceptance; no inference."""
import json,sqlite3
from pathlib import Path
from four_client_acceptance import assess
from frame_task_v1.comparison import stable_hash
from frame_task_v1.task_registry import selected
from gateway import normalized_usage
from delivery import completed


def same_file(root,name,expected):
    path=Path(root)
    for part in Path(name).parts:
        path=path/part
        if path.is_symlink():return False
    try:return path.is_file() and path.read_bytes()==expected.encode()
    except OSError:return False


def final_text(client,directory):
    rows=[json.loads(line) for line in (directory/'candidate.stdout').read_text().splitlines() if line.strip()]
    if client=='hrns':texts=[r['event'].get('text') for r in rows if r.get('event',{}).get('type')=='done']
    elif client=='codex':texts=[r['item'].get('text') for r in rows if r.get('type')=='item.completed' and r.get('item',{}).get('type')=='agent_message']
    elif client=='opencode':texts=[r['part'].get('text') for r in rows if r.get('type')=='text' and isinstance(r.get('part'),dict)]
    else:
        messages=[r['message'] for r in rows if r.get('type')=='message_end' and r.get('message',{}).get('role')=='assistant']
        texts=[''.join(p.get('text','') for p in m.get('content',[]) if p.get('type')=='text') for m in messages]
    return texts[-1] if texts else None


def project(raw,directory,registered,plan,wallet_path,*,run_id,runtime_verified,allow_synthetic=False,native_parent_policy=None):
    directory=Path(directory);client=raw.get('arm');task=registered['task_name']
    oracle,_,_=selected(task);seed=oracle.seed()
    candidate=raw.get('candidate',{});grade=raw.get('grade',{});upper=raw.get('usage_upper',{})
    expected=dict(run_id=run_id,model=plan['model'],wallet_path=str(Path(wallet_path).resolve()),
        input_token_bound=plan['input_bound'],max_output=plan['max_output'],prices=plan['prices'],
        campaign=plan['campaign'],per_run=plan['per_run'],bind_port=0)
    if plan.get('reservation_output') is not None:expected['reservation_output']=plan['reservation_output']
    if client=='codex':expected['request_profile']='codex-common-mcp-summary-v1' if plan.get('codex_reasoning_summary')=='auto' else 'codex-common-mcp-v1'
    parent_policy=False;usage_known=False;model_matches=False;counts_match=False;settlements=0;native_proof=None
    try:
        parent_policy=json.loads((directory/'gateway/profile.json').read_text())==expected
        folders=[p for p in (directory/'gateway').iterdir() if p.is_dir()]
        model_matches=True;tokens=0;receipt_ids=set()
        for folder in folders:
            request=json.loads((folder/'request.json').read_text())
            response=json.loads((folder/'response.json').read_text());payload=(folder/'response.bin').read_bytes()
            normalized=normalized_usage(request['path'],response['content_type'],payload,split_cache_lifetimes='cache_write_12h' in plan['prices'])
            saved=json.loads((folder/'settlement.json').read_text())
            if saved!=normalized:raise ValueError('settlement mismatch')
            reported=completed(payload) if 'event-stream' in response['content_type'] else json.loads(payload)
            model_matches=model_matches and request['body'].get('model')==reported.get('model')==plan['model']
            tokens+=sum(saved.values());settlements+=1;receipt_ids.add(folder.name)
        counts_match=(settlements==raw.get('submitted_requests')==upper.get('requests') and settlements>0)
        usage_known=(counts_match and tokens==upper.get('tokens') and raw.get('unresolved')==0 and raw.get('wallet_halted') is False)
        connection=sqlite3.connect(Path(wallet_path).resolve().as_uri()+'?mode=ro',uri=True)
        try:
            frozen=json.loads(connection.execute('SELECT value FROM config').fetchone()[0])
            entries=connection.execute('SELECT id,actual_tokens,actual_usd,usage FROM requests WHERE run=?',[run_id]).fetchall()
            ledger_known=(frozen==[plan['prices'],plan['campaign'],plan['per_run']] and {r[0] for r in entries}==receipt_ids
                and all(type(r[1]) is int and type(r[2]) is int and r[3] is not None for r in entries)
                and sum(r[1] for r in entries)==tokens and sum(r[2] for r in entries)==upper.get('micro_usd'))
            usage_known=usage_known and ledger_known
        finally:connection.close()

        if raw.get('scripted') is True:
            parent_policy=parent_policy and allow_synthetic is True
        elif raw.get('scripted') is False:
            from native_parent_evidence import verify
            native=verify(directory/'broker',native_parent_policy);native_proof=native
            aligned=(native['verified'] and native.get('requests')==settlements and native.get('tokens')==tokens)
            envelope=(type(plan.get('reservation_output')) is int and isinstance(native_parent_policy,dict)
                and plan['reservation_output']>=native_parent_policy.get('max_output_tokens',0))
            parent_policy=parent_policy and aligned and envelope
            usage_known=usage_known and aligned
        else:parent_policy=False
        parent_policy=parent_policy and client in ('hrns','pi','opencode','codex')
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        parent_policy=False;usage_known=False;model_matches=False
    seeded=raw.get('task')==task and all(same_file(directory/'seed',name,text) for name,text in seed.items())
    protected=grade.get('protected_inputs',grade.get('manifest_unchanged')) is True
    protected=protected and all(same_file(directory/'exported',name,text) for name,text in seed.items()
        if name in ('README.md','Cargo.toml','tests/public.rs'))
    try:text=final_text(client,directory)
    except (OSError,ValueError,TypeError,KeyError):text=None
    record=dict(native_parent_evidence=native_proof,task_name=task,task_sha256=registered['task_sha256'] if seeded else None,
        acceptance_contract_sha256=stable_hash(registered),budget=dict(requests=upper.get('requests'),tokens=upper.get('tokens'),
            estimated=not usage_known,halted=raw.get('wallet_halted')),settlements=settlements,
        unresolved_requests=raw.get('unresolved'),parent_usage_reconciles=usage_known,parent_policy_matches=parent_policy,
        model_identity_matches=model_matches,relay_parent_counts_match=counts_match,
        runtime_unchanged=runtime_verified is True,frontend_bundle_matches=candidate.get('frontend_bundle_matches') is True,
        cleanup_confirmed=all(raw.get(k) is True for k in ('drained','candidate_cleanup_confirmed','workspace_cleanup_confirmed','bridge_stopped')),
        independent_grade_accepted=grade.get('accepted') is True,
        independent_grade_measured=grade.get('measured') is True,
        independent_functional_accepted=grade.get('functional_accepted') if type(grade.get('functional_accepted')) is bool else None,
        public_inputs_preserved=protected,
        final_source_test_counts=raw.get('observed_positive_test_runs'),native_completed=raw.get('native_completed'),final_text=text,
        candidate_exit_code=candidate.get('candidate_exit_code'),timed_out=candidate.get('candidate_timed_out'),
        oom_killed=candidate.get('candidate_oom_killed'),output_truncated=candidate.get('candidate_output_truncated'))
    from grading_transport import verified as verified_grading
    checked=verified_grading(plan,directory,raw.get('final_source'))
    record['grading_transport_verified']=checked
    assessment=assess(record,registered)
    assessment['validity']['grading_transport_matches']=checked
    if not checked:assessment['status']='inconclusive'
    return record,assessment
