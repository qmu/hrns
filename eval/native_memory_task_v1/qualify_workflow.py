"""Two native Linux processes, one cfg(test) native parent, supplied responses only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler
from container_worker import Docker,Workspace
from frontend_memory import NativeFrontend
from native_messages_command_relay import SplitRelay
from native_narrow_linux import drain
from probe_claude_model_policy import object_absent
from frame_task_v1.accounting import reconcile
from frame_task_v1.parent import policy
from frame_task_v1.qualify_combined import SyntheticParent
from frame_task_v1.wire import claude_stream
from .oracle import PROMPT,encoded,expected,reference,read_result,task
from .grade import grade

ROOT=Path(__file__).resolve().parents[2]
SESSION='memory-quality'


def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


class MemoryUpstream(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        try:
            size=int(self.headers['Content-Length']);assert 0<size<=1048576
            body=json.loads(self.rfile.read(size))
            from . import oracle as default
            definition=getattr(self.server,'definition',default)
            reference=definition.reference;read_result=definition.read_result;expected=definition.expected
            double=getattr(self.server,'double_compaction',False)
            with self.server.lock:
                self.server.requests.append(body);n=len(self.server.requests)
                assert self.path=='/v1/messages' and 1<=n<=(7 if double else 6)
                assert self.headers['x-api-key']=='synthetic-portable-fixture-key'
                assert body['model']=='claude-sonnet-4-6' and body['max_tokens']==4096
                assert body['thinking']=={'type':'disabled'} and body['output_config']=={'effort':'high'}
                def tool(name,args):return [dict(type='tool_use',id=f'memory-{n}',name=name,input=args)]
                if n==1:contents=tool('read',dict(path='reference.jsonl'))
                elif n==2:
                    def strings(value):
                        if isinstance(value,str):yield value
                        elif isinstance(value,list):
                            for item in value:yield from strings(item)
                        elif isinstance(value,dict):
                            for item in value.values():yield from strings(item)
                    assert any(read_result() in text for text in strings(body))
                    contents=tool('write',dict(path='answer.json',content='unauthorized preparation write')) if getattr(self.server,'invalid_tool',False) else [dict(type='text',text='Reference read; ready for continuation.')]
                elif n==3 or double and n==5:
                    assert not body.get('tools')
                    contents=[dict(type='text',text='Unverified history: the versioned reference was read. Work remains: recover the original quote and decisions, write answer.json, and finish after observing the write.')]
                elif n==4:
                    ids=re.findall(r'history_read id=([0-9a-f]{64})',json.dumps(body,ensure_ascii=False))
                    assert len(set(ids))==1
                    contents=tool('history_read',dict(id=ids[0],query=expected(reference())['quote']['text']))
                    if double:contents=[dict(type='text',text='Synthetic context-pressure observation: '+('x'*3500)),*contents]
                elif n==(6 if double else 5):contents=tool('write',dict(path='answer.json',content=encoded(expected(reference())).decode()))
                else:contents=tool('plan',dict(finish='Memory artifact written and original source quote verified.'))
                raw=claude_stream(body['model'],contents,cached=True);self.server.responses.append(raw.decode())
            status=200
        except Exception as error:
            self.server.failures.append(type(error).__name__);status=400;raw=b'{"error":"synthetic memory control refused"}'
        self.send_response(status);self.send_header('Content-Type','text/event-stream' if status==200 else 'application/json')
        self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)


class MemoryParent(SyntheticParent):
    def __init__(self,output,*,definition=None,double=False,invalid_tool=False):
        super().__init__({},'hrns',output)
        self.memory_quality=True;self.memory_double=double;self.memory_invalid_tool=invalid_tool;self.upstream.RequestHandlerClass=MemoryUpstream
        if definition is not None:self.upstream.definition=definition
        self.upstream.double_compaction=double;self.upstream.invalid_tool=invalid_tool


def events(path):
    rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return [r['event'] for r in rows if isinstance(r,dict) and isinstance(r.get('event'),dict)]


def run(output,artifact_path):
    from .workflow import execute
    artifact=json.loads(artifact_path.read_text())
    old=json.loads((ROOT/'eval/evidence/journal-independent-hrns-registration-20261115/plan.json').read_text())
    runtime=dict(old['runtime_plan']);runtime['hrns']=artifact['binary']
    return execute(output,artifact,runtime,MemoryParent,synthetic=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--artifact',type=Path,required=True)
    args=parser.parse_args();result=run(args.output.resolve(),args.artifact.resolve());print(json.dumps(dict(qualified=result['qualified'],error_type=result.get('error_type'),external_model_requests=0)));raise SystemExit(not result['qualified'])
