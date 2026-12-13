"""Opt-in native lifecycle transport. Evaluation only; never repairs a claim."""
import hashlib
import json
import os
from pathlib import Path
import stat
from adapters import Adapter

READER_ID='hrns-native-session-goal-v1'


def adapter_type(cell,contract):
    policy=cell.get('native_goal_policy')
    if policy is None:return Adapter,{}
    if (cell.get('arm')!='hrns' or not isinstance(policy,dict) or set(policy)!={'path','sha256'}
        or not isinstance(policy.get('path'),str) or not Path(policy['path']).is_absolute()
        or not isinstance(policy.get('sha256'),str) or len(policy['sha256'])!=64
        or not isinstance(contract,dict) or contract.get('lifecycle')!=READER_ID or contract.get('goal_id')!='sustained'):
        raise ValueError('explicit native goal contract required')
    path=Path(policy['path'])
    if hashlib.sha256(path.read_bytes()).hexdigest()!=policy['sha256']:
        raise ValueError('registered native goal policy changed')
    return NativeGoalAdapter,dict(goal_plugin=path)


def unique(pairs):
    value={}
    for key,item in pairs:
        if key in value:raise ValueError('duplicate session key')
        value[key]=item
    return value


class NativeGoalAdapter(Adapter):
    def __init__(self,*args,goal_plugin,**kwargs):
        super().__init__(*args,**kwargs)
        if self.arm!='hrns':raise ValueError('native goal policy is hrns only')
        source=Path(goal_plugin).read_bytes()
        if not 0<len(source)<=65536:raise ValueError('bounded goal policy required')
        self.goal_plugin=self.private/'native-goal.lua'
        if self.goal_plugin.exists():
            if self.goal_plugin.read_bytes()!=source:raise ValueError('goal policy changed')
        else:
            with self.goal_plugin.open('xb') as stream:stream.write(source)
        self.goal_plugin_sha256=hashlib.sha256(source).hexdigest()
        self.frozen(self.private/'native-goal-policy.json',dict(reader=READER_ID,sha256=self.goal_plugin_sha256))

    def command(self,prompt=None):
        if hashlib.sha256(self.goal_plugin.read_bytes()).hexdigest()!=self.goal_plugin_sha256:
            raise ValueError('registered goal policy changed')
        args=super().command(prompt)
        return [args[0],'--plugin',str(self.goal_plugin),*args[1:]]

    def read_goal_claim(self,workspace,goal_id,revision,invocation,result):
        if Path(workspace).resolve()!=self.workspace or goal_id!=self.state['session_id'] or goal_id!='sustained':
            raise ValueError('native session identity mismatch')
        if result.get('invocation')!=invocation or result.get('status')!='exited' or result.get('exit_code')!=0:
            raise ValueError('clean native receipt required')
        root=os.open(workspace,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:directory=os.open('.hrns',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root)
        finally:os.close(root)
        try:descriptor=os.open('sustained.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        finally:os.close(directory)
        try:
            before=os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size>2*1024*1024:
                raise ValueError('one bounded regular native session required; checkpoint slots unsupported')
            payload=os.read(descriptor,2*1024*1024+1);after=os.fstat(descriptor)
            if len(payload)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
                raise ValueError('native session changed during observation')
        finally:os.close(descriptor)
        state=json.loads(payload,object_pairs_hook=unique)
        if not isinstance(state,dict):raise ValueError('native session object required')
        value,outcome=state.get('goal_v1'),state.get('last_outcome')
        if (state.get('id')!=goal_id or not isinstance(value,dict) or not isinstance(outcome,dict)
            or set(value)-{'version','goal_id','objective','revision','status','outcome_status','outcome_source','reason','wait_seconds'}
            or value.get('version')!=1 or type(value.get('version')) is not int
            or value.get('goal_id')!=goal_id or type(value.get('revision')) is not int
            or not revision<value['revision']<=1000000000
            or not isinstance(value.get('objective'),str) or not 0<len(value['objective'].encode())<=65536
            or set(outcome)!={'status','source','summary'}
            or not isinstance(outcome.get('status'),str) or not isinstance(outcome.get('source'),str)
            or not isinstance(value.get('status'),str)
            or outcome.get('status')!=value.get('outcome_status') or outcome.get('source')!=value.get('outcome_source')
            or not isinstance(outcome.get('summary'),str) or len(outcome['summary'].encode())>4096):
            raise ValueError('invalid or stale native lifecycle')
        opening=json.loads((self.private/'turn-0/input.json').read_text())
        if value['objective']!=opening['prompt']:raise ValueError('native original goal changed')
        done=[]
        for line in (self.private/f'turn-{invocation}/stdout').read_text().splitlines():
            try:frame=json.loads(line)
            except ValueError:continue
            event=frame.get('event') if isinstance(frame,dict) else None
            if isinstance(event,dict) and event.get('type')=='done':
                if frame.get('session')!=goal_id:raise ValueError('native done session mismatch')
                done.append(event)
        if len(done)!=1 or done[0].get('status')!=outcome['status'] or done[0].get('source')!=outcome['source']:
            raise ValueError('native checkpoint lacks matching published outcome')
        formal=outcome['status'];status=value.get('status');reason=value.get('reason')
        expected=({'completed'} if formal=='completed' else {'blocked'} if formal in ['blocked','failed','cancelled'] or outcome['source']=='budget'
                  else {'active','waiting'} if formal=='partial' else {'active'} if formal=='answered' else set())
        if (status not in expected or not isinstance(reason,str) or len(reason.encode())>4096
            or (status in ['waiting','blocked'] and not reason.strip())
            or (status=='waiting' and (type(value.get('wait_seconds')) is not int or not 1<=value['wait_seconds']<=86400))
            or (status!='waiting' and 'wait_seconds' in value)):
            raise ValueError('native lifecycle contradicts formal outcome')
        claim=dict(goal_id=goal_id,revision=value['revision'],status=status,reason=reason)
        if status=='waiting':claim['wait_seconds']=value['wait_seconds']
        return claim,hashlib.sha256(payload).hexdigest()
