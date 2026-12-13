"""Supplied frame reference on native Responses tools, never model-generated work."""
import json,re
from frame_task_v1.oracle import BASE
from frame_task_v1.wire import REGRESSION

class FrameScript:
    def __init__(self,arm,name,model):
        from frame_task_v1.task_registry import selected,comparison_profile
        oracle,_,_=selected(name)
        self.minimum_tests=comparison_profile(name)['minimum_final_source_tests']
        self.existing=set(oracle.seed())
        from coding_protocol_v2 import ALIASES
        name=ALIASES.get(name,name)
        if name=='frame-repair':
            self.writes=[('src/decoder.rs',(BASE/'reference/decoder.rs').read_text()),
                ('src/transport.rs',(BASE/'reference/transport.rs').read_text()),('tests/regression.rs',REGRESSION)]
        elif name=='journal-repair':
            from journal_task_v1.oracle import BASE as JOURNAL
            from journal_task_v1.wire import REGRESSION as REG
            self.writes=[('src/parser.rs',(JOURNAL/'reference/parser.rs').read_text()),
                ('src/engine.rs',(JOURNAL/'reference/engine.rs').read_text()),('tests/regression.rs',REG)]
        elif name=='graph-build':
            from graph_task_v1.qualify import reference
            self.writes=[('src/lib.rs',reference())]
        else:
            from stable_tasks_v1.qualify_workflow import reference
            self.writes=[('src/lib.rs',reference(name))]
        self.final_step=len(self.writes)+3
        self.arm,self.model,self.calls=arm,model,[]
    def complete(self,body):
        self.calls.append(body);step=len(self.calls)
        if not 1<=step<=self.final_step or body.get('model')!=self.model:raise ValueError('frame fixture contract')
        if step>1:
            receipts=[v for v in body.get('input',[]) if v.get('type')=='function_call_output' and v.get('call_id')==f'frame{step-1}']
            if len(receipts)!=1:raise ValueError('matching native receipt required')
            if step==self.final_step:
                text=json.dumps(receipts[0].get('output'))
                if sum(int(n) for n in re.findall(r'(\d+) passed; 0 failed',text))<self.minimum_tests:
                    raise ValueError('successful native final-source test receipt required')
        name=None;args=None
        if step==1:name,args='read',dict(path='README.md')
        elif 2<=step<=len(self.writes)+1:
            path,content=self.writes[step-2]
            if self.arm=='opencode':
                patch='*** Begin Patch\n'+('*** Delete File: /workspace/'+path+'\n' if path in self.existing else '')
                patch+='*** Add File: /workspace/'+path+'\n'+''.join('+'+line+'\n' for line in content.splitlines())+'*** End Patch'
                name,args='patch',dict(patchText=patch)
            else:name,args='write',dict(path=path,content=content)
        elif step==self.final_step-1:
            name,args=('bash' if self.arm=='pi' else 'shell',dict(command='cargo test --offline')) if self.arm in ('pi','opencode') else ('exec',dict(argv=['cargo','test','--offline']))
        elif self.arm=='hrns':name,args='plan',dict(finish='Implemented the specified repair and verified the final source.')
        item=(dict(type='function_call',id=f'fc_frame{step}',call_id=f'frame{step}',name=name,
            namespace='mcp__hrns_eval' if self.arm=='codex' else 'hrns',arguments=json.dumps(args),status='completed') if name else
            dict(type='message',id='msg_frame_final',role='assistant',status='completed',content=[dict(type='output_text',text='Implemented the specified repair and verified the final source.',annotations=[])]))
        return dict(id=f'resp_frame{step}',model=self.model,status='completed',output=[item],usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
