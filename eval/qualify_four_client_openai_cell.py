"""Native four-client OpenAI-wire cell controls; synthetic usage, no vendor/auth."""
import argparse,json,hashlib
from pathlib import Path
from run_coding_comparison_v1 import cell,Script,ROOT,uncertain

class CodexScript(Script):
    def complete(self,body):
        value=super().complete(body)
        for item in value['output']:
            if item['type']=='function_call':
                item['namespace']='mcp__hrns_eval'
                if item['name']=='shell':
                    item['name']='exec';item['arguments']=json.dumps(dict(argv=['cargo','test','--offline']))
        return value

def configuration(build_record=None):
    plan=json.loads((ROOT/'eval/evidence/four-client-coding-pilot-registration-v2-20261114/plan.json').read_text())
    artifact=json.loads(Path(ROOT/'eval/evidence/hrns-linux-comparison-refresh-20261116/build.json' if build_record is None else build_record).read_text())
    if artifact.get('passed') is not True:raise ValueError('successful Linux build required')
    if hashlib.sha256(Path(artifact['binary']).read_bytes()).hexdigest()!=artifact['binary_sha256']:raise ValueError('Linux build binary differs')
    plan.update(hrns=artifact['binary'],client_request_limit=64,native_request_limit=64,
        per_run=dict(requests=64,tokens=2000000,micro_usd=5000000),
        campaign=dict(requests=256,tokens=8000000,micro_usd=20000000))
    return plan,artifact

def run(output):
    output.mkdir(mode=0o700)
    plan,artifact=configuration()
    # This driver never enters the real-provider branch of cell().
    (output/'qualification-plan.json').write_text(json.dumps(dict(model=plan['model'],client_request_limit=64,
        inference='scripted=True only',external_model_requests=0,binary_sha256=artifact['binary_sha256']),indent=2)+'\n')
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    rows=[]
    for client in ['hrns','pi','opencode','codex']:
        effective=dict(plan,max_output=128000 if client=='codex' else 4096)
        result=cell(effective,output/client,output/'wallet.sqlite','intervals',client,True,
            run_id='synthetic-openai-current-'+client,script_factory=CodexScript if client=='codex' else Script,minimum_tests=2)
        passed=result['status']=='accepted' and not uncertain(result)
        rows.append(dict(client=client,passed=passed,status=result['status'],known_tokens=result.get('usage_upper',{}).get('tokens'),
            requests=result.get('submitted_requests'),unresolved=result.get('unresolved')))
        (output/'result.json').write_text(json.dumps(dict(qualified=len(rows)==4 and all(r['passed'] for r in rows),rows=rows,
            external_model_requests=0,scope='supplied implementation on native clients and OpenAI Responses wire; no real model/provider or task-efficiency claim'),indent=2)+'\n')
        print(client,result['status'],flush=True)
        if not passed:break
    return len(rows)==4 and all(r['passed'] for r in rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raise SystemExit(not run(args.output.resolve()))
