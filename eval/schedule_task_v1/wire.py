"""Synthetic native-tool qualification, never evidence of autonomous solving."""
import json
import re
from pathlib import Path

REGRESSION = '''
#[cfg(test)]
mod focused {
    use super::*;
    #[test]
    fn skip_nonfitting_and_continue() {
        let jobs = [("a",2),("b",2),("c",1)].into_iter()
            .map(|(id,cost)|Job{id:id.into(),cost,deps:vec![]}).collect::<Vec<_>>();
        assert_eq!(schedule(&jobs,3).unwrap(),vec![vec!["a","c"],vec!["b"]]);
    }
}
'''

class Script:
    def __init__(self,arm,name,model):
        assert name=='job-waves'
        self.arm,self.model,self.calls=arm,model,[]

    def complete(self,body):
        self.calls.append(body)
        step=len(self.calls)
        outputs=[item.get('output','') for item in body.get('input',[])
                 if item.get('type')=='function_call_output']
        observed='\n'.join(x if isinstance(x,str) else json.dumps(x) for x in outputs)
        name=args=None
        if step==1:
            name='read'
            tools=[]
            for tool in body.get('tools',[]):
                tools.extend(tool.get('tools',[]) if tool.get('type')=='namespace' else [tool])
            tool=next(t for t in tools if t.get('name')==name)
            properties=tool.get('parameters',{}).get('properties',{})
            key=next(k for k in ('path','filePath','file_path') if k in properties)
            args={key:'/workspace/README.md' if self.arm=='opencode' else 'README.md'}
        elif step==2:
            if 'deterministic resource-bounded dependency-wave planner' not in observed:
                raise ValueError('native README read not observed')
            content=Path(__file__).with_name('reference.rs').read_text()+REGRESSION
            if self.arm=='opencode':
                name='patch'
                args=dict(patchText='*** Begin Patch\n*** Delete File: /workspace/src/lib.rs\n*** Add File: /workspace/src/lib.rs\n'+''.join('+'+line+'\n' for line in content.splitlines())+'*** End Patch')
            else:name,args='write',dict(path='src/lib.rs',content=content)
        elif step==3:
            name,args=('exec',dict(argv=['cargo','test','--offline'])) if self.arm=='hrns' else ('bash' if self.arm=='pi' else 'shell',dict(command='cargo test --offline'))
        elif step==4:
            counts=[int(n) for n in re.findall(r'(\d+) passed; 0 failed',observed)]
            if sum(counts)<4:raise ValueError('four successful native tests not observed')
            if self.arm=='hrns':name,args='plan',dict(finish='Synthetic reference and four tests verified; no autonomous solving measured.',finish_status='completed')
        else:raise ValueError('synthetic script exhausted')
        output=[dict(type='function_call',id=f'fc{step}',call_id=f'call{step}',name=name,namespace='hrns',arguments=json.dumps(args),status='completed')] if name else [dict(type='message',id='final',role='assistant',status='completed',content=[dict(type='output_text',text='Synthetic reference and four tests verified; no autonomous solving measured.',annotations=[])])]
        return dict(id=f'resp{step}',model=self.model,status='completed',output=output,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
