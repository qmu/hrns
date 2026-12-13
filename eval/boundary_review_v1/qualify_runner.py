"""Four scripted reviews through actual native parent; not real model evidence."""
import argparse
import json
import socket
from pathlib import Path
from frame_task_v1.qualify_combined import SyntheticParent,Upstream
from frame_task_v1.wire import claude_stream
from .cases import ordered
from .runner import execute


class ReviewUpstream(Upstream):
    def do_POST(self):
        try:
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            with self.server.lock:
                self.server.requests.append(body);i=len(self.server.requests)-1
                assert 0<=i<4 and not body.get('tools')
                if getattr(self.server,'fault',False) and i==1:
                    self.close_connection=True;self.connection.shutdown(socket.SHUT_RDWR);self.connection.close();return
                assert body['model']=='claude-sonnet-4-6' and body['thinking']=={'type':'disabled'}
                assert self.headers['x-api-key']=='synthetic-portable-fixture-key'
                text=self.server.rows[i]['expected']+'\nSynthetic reference explanation, not model reasoning.'
                raw=claude_stream(body['model'],[dict(type='text',text=text)],cached=True)
                self.server.responses.append(raw.decode())
            status=200
        except Exception as error:
            self.server.failures.append(type(error).__name__);status=400;raw=b'{"error":"review control refused"}'
        self.send_response(status);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)


class ReviewParent(SyntheticParent):
    def __init__(self,output,rows,fault=False):
        super().__init__({},'hrns',output)
        self.upstream.RequestHandlerClass=ReviewUpstream;self.upstream.rows=rows;self.upstream.fault=fault
        self.output=output


def run(output,fault=False):
    output.mkdir();rows=ordered()[:4];parent=ReviewParent(output/'parent',rows,fault)
    result=execute(rows,output/'run',parent)
    if fault:
        assert [r['status'] for r in result['rows']]==['matched','inconclusive','unexercised','unexercised']
        assert result['parent']['process_group_absent'] and result['parent']['records_retained']
        assert result['accounting']['matched'] is False and len(parent.upstream.requests)==2
    else:
        assert result['qualified'] and all(r['status']=='matched' for r in result['rows'])
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--fault',action='store_true');a=p.parse_args();print(json.dumps(run(a.output,a.fault)))
