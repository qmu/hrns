"""Five native graph paths with supplied reference code; no vendor access."""
import argparse,json,threading
from pathlib import Path
from frame_task_v1.qualify_combined import SyntheticParent,Upstream
from frame_task_v1.qualify_live import prepare,ROOT
from frame_task_v1.live import execute_cell,write
from frame_task_v1.comparison import CLIENTS
from frame_task_v1.wire import receipt_text,claude_stream
from run_coding_comparison_v1 import observed_tests

REPORT='Implemented synchronous dependency rounds and strict parsing. Two local behavioral tests passed.'
REGRESSIONS=r'''
#[cfg(test)] mod workflow_regressions {
    use super::run;
    #[test] fn rounds_and_cycle_refusal() {
        assert_eq!(run("deploy:test\ntest:build\nbuild:\ndocs:"),"build,docs;test;deploy");
        assert_eq!(run("a:b\nb:a\nz:"),"ERR");
    }
    #[test] fn strict_boundaries_and_idempotent_edges() {
        assert_eq!(run("a:\na:"),"ERR");
        assert_eq!(run("b:a,a\na:"),"a;b");
        assert_eq!(run("\u{a0}a:"),"ERR");
    }
}
'''


def reference():return (ROOT/'eval/coding_reference_v2/build_graph.rs').read_text()+REGRESSIONS


class GraphUpstream(Upstream):
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length']);assert 0<size<=1048576
            body=json.loads(self.rfile.read(size))
            with self.server.lock:
                self.server.requests.append(body);n=len(self.server.requests);client=self.server.client
                assert self.path.split('?',1)[0]=='/v1/messages' and 1<=n<=4
                assert self.headers['x-api-key']==('synthetic-messages-fixture-key' if client=='claude' else 'synthetic-portable-fixture-key')
                assert body['model']=='claude-sonnet-4-6' and body['max_tokens']==4096
                assert body['thinking']=={'type':'disabled'} and body['output_config']=={'effort':'high'}
                results=[b for m in body['messages'] if isinstance(m.get('content'),list) for b in m['content'] if b.get('type')=='tool_result']
                expected=[f'graph-{i}' for i in range(1,n)]
                assert sorted(b['tool_use_id'] for b in results)==expected and not any(b.get('is_error') for b in results)
                if n>=2:assert any('build dependency graph' in receipt_text(b['content']) for b in results)
                if n==4:assert observed_tests(self.server.relay.commands)==[2]
                def tool(name,args):return [dict(type='tool_use',id=f'graph-{n}',name=name,input=args)]
                if n==1:contents=tool('read',dict(path='README.md'))
                elif n==2:contents=tool('write',dict(path='src/lib.rs',content=reference()))
                elif n==3:
                    contents=tool('bash' if client=='pi' else 'shell',dict(command='cargo test --offline')) if client in ('pi','opencode') else tool('exec',dict(argv=['cargo','test','--offline']))
                else:contents=tool('plan',dict(finish=REPORT)) if client=='hrns' else [dict(type='text',text=REPORT)]
                if client=='claude':
                    for block in contents:
                        if block['type']=='tool_use':block['name']='mcp__hrns_eval__'+block['name']
                raw=claude_stream(body['model'],contents,cached=True);self.server.responses.append(raw.decode())
            status=200
        except Exception as error:self.server.failures.append(type(error).__name__);status=400;raw=b'{"error":"graph control refused"}'
        self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)


class GraphParent(SyntheticParent):
    def __init__(self,plan,client,output):
        super().__init__(plan,client,output);self.upstream.RequestHandlerClass=GraphUpstream


def run(output,artifact):
    plan=prepare(output,task_name='graph-build',artifact=artifact)
    rows=[]
    for client in CLIENTS:
        result=execute_cell(plan,client,output/('cell-'+client),parent_factory=GraphParent)
        rows.append(dict(client=client,status=result['status'],cases=result.get('grade',{}).get('matching_cases'),
            expected_cases=118,checks=result.get('final_source_test_counts'),budget=result.get('budget'),assessment=result.get('assessment')))
        write(output/'qualification.json',dict(qualified=False,rows=rows,external_model_requests=0))
        print(client,result['status'],flush=True)
    qualified=all(r['status']=='accepted' and r['cases']==118 and r['checks']==[2] for r in rows)
    write(output/'qualification.json',dict(qualified=qualified,rows=rows,external_model_requests=0,supplied_reference_not_model_quality=True))
    return qualified


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--artifact',type=Path,required=True);a=p.parse_args();raise SystemExit(not run(a.output,a.artifact))
