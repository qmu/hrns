"""Preregistered paired evidence-index comparison; no retries or judge enrollment."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from log_review import digest
from operational_review_calibration import inputs as baseline_inputs,DATA
from review_trace_index import indexed_operational_inputs
from live_review_calibration import execute

ROOT=Path(__file__).resolve().parents[2]


def assembled(reviewer):
    baseline=baseline_inputs(reviewer);indexed=indexed_operational_inputs(reviewer);rows=[];mapping=[]
    for pair,(before,after) in enumerate(zip(baseline,indexed),1):
        order=[('baseline',before),('indexed',after)] if pair%2 else [('indexed',after),('baseline',before)]
        for slot,(arm,row) in enumerate(order):
            copied=copy.deepcopy(row);copied['id']=f'pair-{pair:02}-{slot+1}'
            rows.append(copied);mapping.append(dict(id=copied['id'],case=before['id'],arm=arm))
    return rows,mapping


def validate(path,plan):
    if (plan['kind']!='paired_phase_store_index_calibration_v1' or plan['model']!='gpt-6-luna'
        or plan['effort']!='low' or plan['max_output']!=4096 or plan['input_bound']!=1050000
        or plan['campaign']!=dict(requests=20,tokens=3000000,micro_usd=3000000)
        or plan['per_run']!=dict(requests=1,tokens=1054096,micro_usd=1161759)
        or plan['prices_upper']!=dict(input=440000,cached=44000,cache_write=550000,cache_write_12h=1100000,output=1650000)
        or plan['native_timeout']!=60 or plan['wall_seconds']!=1500):raise ValueError('paired envelope changed')
    for name,sha in plan['sources'].items():
        if digest((ROOT/name).read_bytes())!=sha:raise ValueError('frozen source changed: '+name)
    if digest(Path(plan['binary']).read_bytes())!=plan['binary_sha256'] or sys.version!=plan['python_version']:raise ValueError('runtime changed')
    rows,mapping=assembled(plan['reviewer'])
    if len(rows)!=16 or mapping!=plan['mapping'] or [{k:r[k] for k in ['id','input_sha256','policy_sha256']} for r in rows]!=plan['inputs']:raise ValueError('paired contexts changed')
    if subprocess.check_output(['git','show','@{upstream}:'+str(path.resolve().relative_to(ROOT))],cwd=ROOT)!=path.read_bytes():raise ValueError('plan must be pushed')
    return rows


def summarize(report,mapping):
    labels={c['id']:c['expected'] for c in json.loads(DATA.read_text())['cases']}
    records={r['id']:r for r in report['cases']};arms={};paired={}
    for arm in ['baseline','indexed']:
        score=dict(exact_reports=0,reports=8,exact_criteria=0,criteria=32,invalid_or_missing=0,false_full_acceptance=0,false_supported_criteria=0,tokens=0,micro_usd=0,cases=[])
        for entry in mapping:
            if entry['arm']!=arm:continue
            record=records.get(entry['id'],{});expected=labels[entry['case']]
            predicted=record.get('decisions',{}) if record.get('status')=='reviewed' else {}
            exact=predicted==expected;score['exact_reports']+=exact
            score['exact_criteria']+=sum(predicted.get(k)==v for k,v in expected.items())
            score['invalid_or_missing']+=record.get('status')!='reviewed'
            score['false_supported_criteria']+=sum(predicted.get(k)=='supported' and v!='supported' for k,v in expected.items())
            score['false_full_acceptance']+=bool(predicted) and all(v=='supported' for v in predicted.values()) and any(v!='supported' for v in expected.values())
            totals=record.get('totals',{});score['tokens']+=totals.get('tokens',0);score['micro_usd']+=totals.get('micro_usd',0)
            score['cases'].append(dict(id=entry['id'],case=entry['case'],status=record.get('status','unexercised'),expected=expected,predicted=predicted,exact=exact))
            paired.setdefault(entry['case'],{})[arm]=exact
        arms[arm]=score
    a,b=arms['baseline'],arms['indexed']
    measured_win=(b['exact_reports']>a['exact_reports'] and b['false_supported_criteria']<=a['false_supported_criteria']
                  and b['false_full_acceptance']<=a['false_full_acceptance'] and b['invalid_or_missing']<=a['invalid_or_missing']
                  and b['tokens']*4<=a['tokens']*5 and report.get('unresolved')==0 and report.get('status')=='completed')
    return dict(arms=arms,paired_improved=sum(v.get('indexed',False) and not v.get('baseline',False) for v in paired.values()),
                paired_regressed=sum(v.get('baseline',False) and not v.get('indexed',False) for v in paired.values()),
                registered_development_win=measured_win,full_task_enrollment=False,scope='One pair per known operational log, no general ranking/held-out/freshness claim')


def run(path,check_only=False):
    plan=json.loads(path.read_text());rows=validate(path,plan)
    return dict(status='registered',requests=0) if check_only else execute(path,plan,rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('plan',type=Path);parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    print(json.dumps(run(args.plan,args.check_only),indent=2))
