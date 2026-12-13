"""Evaluation-only candidate-selected continuation gate, never a work planner.

A completed CLI receipt and a new candidate-owned lifecycle revision are required
before a neutral follow-up. Missing/uncertain delivery is never replayed.
"""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import stat

NEUTRAL='Continue the existing task. Inspect current state before repeating any side effects.'


def read_claim(workspace,goal_id,revision):
    directory=os.open(workspace,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        descriptor=os.open('GOAL_STATE.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        try:
            before=os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size>8192:
                raise ValueError('lifecycle must be one bounded regular file')
            payload=os.read(descriptor,8193);after=os.fstat(descriptor)
            if len(payload)!=before.st_size or len(payload)>8192 or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
                raise ValueError('lifecycle changed during observation')
        finally:os.close(descriptor)
    finally:os.close(directory)
    def unique(pairs):
        value={}
        for key,item in pairs:
            if key in value:raise ValueError('duplicate lifecycle key')
            value[key]=item
        return value
    claim=json.loads(payload,object_pairs_hook=unique)
    if (not isinstance(claim,dict) or set(claim)-{'goal_id','revision','status','reason','wait_seconds'}
        or claim.get('goal_id')!=goal_id or type(claim.get('revision')) is not int
        or not revision<claim['revision']<=1_000_000_000
        or claim.get('status') not in ['active','waiting','completed','blocked']):
        raise ValueError('invalid or stale candidate lifecycle')
    reason=claim.get('reason','')
    if not isinstance(reason,str) or len(reason.encode())>4096:
        raise ValueError('bounded lifecycle reason required')
    if claim['status'] in ['waiting','blocked'] and not reason.strip():
        raise ValueError('waiting/blocked reason required')
    if claim['status']=='waiting':
        if type(claim.get('wait_seconds')) is not int or not 1<=claim['wait_seconds']<=86400:
            raise ValueError('bounded candidate-selected wait required')
    elif 'wait_seconds' in claim:raise ValueError('wait applies only to waiting')
    return claim,hashlib.sha256(payload).hexdigest()


class GoalContinuation:
    def __init__(self,directory,adapter,goal_id,goal,started_at,wall_seconds,max_invocations,
                 admission_guard,guard_id,observation_guard=None,observation_guard_id=None,
                 claim_reader=None,claim_reader_id=None):
        self.directory=Path(directory).resolve()
        if self.directory.is_relative_to(adapter.workspace) or adapter.workspace.is_relative_to(self.directory):
            raise ValueError('controller and candidate state must be separate')
        self.directory.mkdir(parents=True,exist_ok=True);self.directory.chmod(0o700)
        if (not isinstance(goal_id,str) or not 1<=len(goal_id)<=128 or not isinstance(goal,str) or not goal or len(goal.encode())>65536
            or type(max_invocations) is not int or not 1<=max_invocations<=10000
            or type(wall_seconds) is not int or not 1<=wall_seconds<=31*86400
            or not isinstance(started_at,(float,int)) or isinstance(started_at,bool) or not math.isfinite(started_at)
            or not callable(admission_guard) or not guard_id):raise ValueError('bounded frozen continuation contract required')
        if observation_guard is not None and not callable(observation_guard):raise ValueError('callable observation guard required')
        if (observation_guard is None)!=(observation_guard_id is None):raise ValueError('observation guard identity required')
        if (claim_reader is None)!=(claim_reader_id is None) or (claim_reader is not None and (not callable(claim_reader) or not claim_reader_id)):
            raise ValueError('registered claim reader identity required')
        if (getattr(adapter,'executor_socket',None) or getattr(adapter,'server_url',None)) and observation_guard is None:
            raise ValueError('persistent executor/server requires a frozen quiescence guard')
        self.adapter,self.goal_id,self.goal=adapter,goal_id,goal
        self.claim_reader=claim_reader
        self.admission_guard=admission_guard;self.observation_guard=observation_guard
        self.deadline=started_at+wall_seconds;self.max_invocations=max_invocations
        plan=dict(goal_id=goal_id,goal=goal,started_at=started_at,
            wall_seconds=wall_seconds,max_invocations=max_invocations,guard_id=guard_id,
            observation_guard_id=observation_guard_id,adapter_private=str(adapter.private),neutral=NEUTRAL)
        if claim_reader_id is not None:plan['claim_reader_id']=claim_reader_id
        adapter.frozen(self.directory/'plan.json',plan)
        self.path=self.directory/'state.json'
        if not self.path.exists():self.save(dict(phase='initial',invocations=0,revision=0,last_observed=started_at))

    def save(self,state,path=None):
        path=path or self.path
        temporary=path.with_name(path.name+'.pending')
        with temporary.open('w') as stream:
            json.dump(state,stream);stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
        descriptor=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(descriptor)
        finally:os.close(descriptor)

    def stop(self,state,reason):
        state.update(phase='stopped',reason=reason);self.save(state)
        return dict(status='stopped',reason=reason)

    def step(self,now,invocation_timeout):
        if not isinstance(now,(float,int)) or isinstance(now,bool) or not math.isfinite(now) or type(invocation_timeout) not in [int,float] or not math.isfinite(invocation_timeout) or invocation_timeout<=0:
            raise ValueError('finite clock and positive invocation timeout required')
        with (self.directory/'controller.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            state=json.loads(self.path.read_text())
            if state['phase']=='stopped':return dict(status='stopped',reason=state['reason'])
            if state['phase'] in ['claimed_completed','claimed_blocked']:
                return dict(status=state['phase'],claim=state['claim'])
            if now<state['last_observed']:return self.stop(state,'clock_regression')
            state['last_observed']=now
            if state['phase']=='dispatching':
                prompt=self.goal if state['invocations']==1 else NEUTRAL
                try:result=self.adapter.recover_result(state['invocation'],prompt)
                except (OSError,RuntimeError,ValueError):return self.stop(state,'delivery_uncertain_no_replay')
                state.update(phase='returned',result=result);self.save(state)
            if state['phase']=='returned':return self.observe(state,now)
            if now>=self.deadline:return self.stop(state,'wall_deadline')
            if state['phase']=='waiting' and now<state['not_before']:
                self.save(state);return dict(status='waiting',next_at=state['not_before'])
            if state['invocations']>=self.max_invocations:return self.stop(state,'invocation_cap')
            if self.admission_guard() is not True:return self.stop(state,'budget_not_admitted')
            if self.adapter.state_path.exists():self.adapter.state=json.loads(self.adapter.state_path.read_text())
            invocation=self.adapter.state['invocations']
            if invocation!=state['invocations']:return self.stop(state,'adapter_counter_mismatch')
            prompt=self.goal if state['phase']=='initial' else NEUTRAL
            state.update(phase='dispatching',invocation=invocation,invocations=invocation+1);self.save(state)
            # Intent remains durable if invoke raises or the controller dies.
            result=self.adapter.invoke(prompt,timeout=min(invocation_timeout,self.deadline-now))
            if result.get('invocation')!=invocation:return self.stop(state,'invocation_receipt_mismatch')
            state.update(phase='returned',result=result);self.save(state)
            return self.observe(state,now+result.get('elapsed_s',0))

    def observe(self,state,observed_at):
        result=state['result']
        if result.get('status')!='exited' or result.get('exit_code')!=0:return self.stop(state,'cli_failed')
        observation_phase='lifecycle'
        try:
            # Also require the adapter's dead-process/complete-input receipt check.
            prompt=self.goal if state['invocations']==1 else NEUTRAL
            if self.adapter.recover_result(state['invocation'],prompt)!=result:
                return self.stop(state,'receipt_changed')
            receipt=self.directory/('observation-'+str(state['invocation'])+'.json')
            if receipt.exists():
                observation=json.loads(receipt.read_text())
                if observation['result']!=result:raise ValueError('observation receipt changed')
                claim,digest=observation['claim'],observation['claim_sha256']
                observed_at=observation['observed_at']
                if claim['goal_id']!=self.goal_id or claim['revision']<=state['revision']:
                    raise ValueError('stale observation receipt')
            else:
                def read():
                    if self.claim_reader is not None:
                        return self.claim_reader(self.adapter.workspace,self.goal_id,state['revision'],state['invocation'],result)
                    return read_claim(self.adapter.workspace,self.goal_id,state['revision'])
                if self.observation_guard:
                    observation_phase='observation_guard'
                    with self.observation_guard():
                        observation_phase='lifecycle'
                        claim,digest=read()
                        observation_phase='observation_guard'
                    observation_phase='lifecycle'
                else:claim,digest=read()
                self.save(dict(result=result,claim=claim,claim_sha256=digest,observed_at=observed_at),receipt)
        except (OSError,RuntimeError,ValueError,RecursionError):
            return self.stop(state,'observation_guard_unavailable' if observation_phase=='observation_guard' else 'invalid_or_stale_lifecycle')
        state.update(claim=claim,claim_sha256=digest,revision=claim['revision'],last_observed=max(state['last_observed'],observed_at))
        status=claim['status']
        if status=='waiting':
            wake=observed_at+claim['wait_seconds']
            if wake>=self.deadline:return self.stop(state,'candidate_wait_exceeds_deadline')
            state.update(phase='waiting',not_before=wake)
        elif status=='active':state['phase']='continue'
        else:state['phase']='claimed_completed' if status=='completed' else 'claimed_blocked'
        self.save(state)
        # Completion is a candidate claim, never independent acceptance.
        return dict(status=state['phase'],revision=state['revision'],claim_sha256=digest)
