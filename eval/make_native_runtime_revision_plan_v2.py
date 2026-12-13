"""New condition after protocol/snapshot implementation changes; preserve failed v1."""
import argparse
import json
from pathlib import Path
from make_native_runtime_revision_plan import ROOT, digest, make


def make_v2(binary):
    plan=make(binary)
    plan['kind']='native_retained_browser_runtime_revision_v2'
    plan['evidence']='eval/evidence/native-runtime-revision-development-2.json'
    plan['previous_condition']='eval/evidence/native-runtime-revision-interpretation-1.json'
    plan['changes_from_previous']=['Parent-observed exact model-tool count contracts in training and deployment.',
        'Generator now receives exact native structured snapshot schema.',
        'Same retained source, fault, fixed rounds, models, budgets and six-stage artifact checks.']
    contract={'acquire_invoices':1,'finish':1}
    plan['trainings'][0]['specification']['cases'][0]['model_tool_calls']=contract
    plan['trainings'][0]['specification']['objective']+=' Caller protocol is fixed: acquire_invoices is called once with no arguments, then finish once. DOM discovery and any required fresh-page continuation must happen within that single tool invocation. Do not require model-selected arguments or another acquire_invoices call. Use the actual structured snapshot schema from the native guide.'
    plan['runtime_revision']['deployment_model_tool_calls']=contract
    plan['acceptance'].append('Native parent count receipts independently match the identical one-acquire/one-finish protocol for training and deployment.')
    for name in ['eval/make_native_runtime_revision_plan_v2.py']:
        plan['source_sha256'][name]=digest(ROOT/name)
    return plan

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--binary',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.output.open('x') as stream:stream.write(json.dumps(make_v2(args.binary),indent=2)+'\n')
