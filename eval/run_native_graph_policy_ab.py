"""One preregistered ABBA native graph campaign; no retry-until-pass."""
import argparse,json
from pathlib import Path
import run_native_graph_policy_cell as cell

ORDER=['baseline','concise','concise','baseline']


def verify(path,plan):
    assert plan['kind']=='native_graph_policy_ab_v1' and plan['order']==ORDER
    assert len(plan['cells'])==4 and plan['attempts_per_cell']==1
    output=cell.ROOT/plan['output']
    cells=[]
    for index,name in enumerate(plan['cells']):
        selected=cell.ROOT/name;value=json.loads(selected.read_text());cell.verify(selected,value)
        assert value['arm']==ORDER[index]
        assert cell.ROOT/value['output']==output/f'cell-{index}-{ORDER[index]}'
        cells.append((selected,value))
    common=['task','model','effort','thinking','reasoning_effort','reasoning_summary','verbosity',
            'requests','max_output','input_bound','max_tokens','wall','timeout','command_cap',
            'prompt','completion_marker','hrns','parent','helper_image','rust_image','runtimes','sources']
    for _,value in cells[1:]:
        assert all(value[key]==cells[0][1][key] for key in common)
    assert plan['max_provider_requests']==32 and plan['uniform_reservation_equivalent_usd']==33.42336
    return output,cells


def summarize(rows):
    pairs=[]
    for baseline,candidate in [(0,1),(3,2)]:
        a,b=rows[baseline],rows[candidate]
        comparable=a.get('status')==b.get('status')=='accepted'
        item=dict(baseline_cell=baseline,candidate_cell=candidate,equally_accepted=comparable)
        if comparable:
            x,y=a['budget']['tokens'],b['budget']['tokens']
            item.update(baseline_tokens=x,candidate_tokens=y,candidate_token_ratio=y/x if x else None)
        pairs.append(item)
    return pairs


def run(path):
    plan=json.loads(path.read_text());output,cells=verify(path,plan)
    # The campaign definition itself must also be the pushed version.
    committed=__import__('subprocess').check_output(['git','show','@{upstream}:'+str(path.relative_to(cell.ROOT))],cwd=cell.ROOT)
    assert committed==path.read_bytes()
    assert not output.exists() and not any((cell.ROOT/p['output']).exists() for _,p in cells)
    output.mkdir(mode=0o700);(output/'campaign.json').write_bytes(path.read_bytes())
    rows=[];stopped=None
    for index,(selected,value) in enumerate(cells):
        if stopped is not None:
            rows.append(dict(arm=value['arm'],status='unexercised',reason=stopped))
            continue
        try:
            result=cell.run(selected,cell.ROOT/value['output']);result=dict(result,arm=value['arm'])
        except Exception as error:
            result=dict(arm=value['arm'],status='inconclusive',error_type=type(error).__name__)
        rows.append(result)
        if result['status']=='inconclusive' or not result.get('known_accounting') or not result.get('client_usage_reconciles') or not result.get('runtime_unchanged') or not result.get('model_identity_qualified'):
            stopped=f'cell-{index} uncertainty; no remaining cell admitted'
        (output/'result.json').write_text(json.dumps(dict(rows=rows,stopped=stopped),indent=2)+'\n')
    report=dict(closed=True,rows=rows,stopped=stopped,pairs=summarize(rows),
                scope='Two predetermined repetitions of one exposed family; no general ranking')
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--check-only',action='store_true');args=parser.parse_args();path=args.plan.resolve()
    if args.check_only:verify(path,json.loads(path.read_text()));print('all four pushed cell registrations and runtimes match')
    else:
        result=run(path);print(json.dumps(dict(closed=result['closed'],stopped=result['stopped'],pairs=result['pairs'])))
