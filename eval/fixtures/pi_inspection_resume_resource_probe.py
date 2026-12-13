"""Frozen model-produced extension activation on Pi; synthetic responses only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import stat
import subprocess
import time

from pi_managed_resource_probe import HOLD, Sampler, bounded_line, call, descendants, finish, invoke, put, reported

README = '日本語\n"\\\x01' * 800
PARENT = r'''
local approved
hrns.tool{name='validate_activate_probe',description='Frozen independent check and activation.',parameters=hrns.object({}),run=function()
 assert(hrns.live_status().active=='initial' and not hrns.tools.inspect_project,'unverified startup')
 local r=hrns.check_candidate('candidate.lua')
 assert(r.accepted,hrns.encode(r));approved=r.candidate.id
 return hrns.activate_candidate(approved)
end}
hrns.tool{name='observe_probe',description='Frozen post-activation invariants.',parameters=hrns.object({}),run=function(_,ctx)
 assert(hrns.live_status().active==approved and hrns.live_status().epoch==1)
 assert(ctx.state.plan[1].id=='remaining' and ctx.state.plan[1].status=='pending')
 assert(hrns.decode(ctx.state.task_prompt).parent_memory[1]==string.rep('p',8000))
 assert(host.budget_status().requests_remaining==1,'model budget reset')
 local notice=false
 for _,m in ipairs(ctx.state.messages) do
  if type(m.content)=='string' and m.content:find('Live harness change: initial -> ',1,true)
   and m.content:find('. validated activation',1,true) then notice=true end
 end
 assert(notice,'revision notice missing')
 return {observed=true}
end}
'''


def observer():
    return r'''
local inspected=false
hrns.on('tool_end',function(e)
 assert(not e.is_error,hrns.encode(e))
 if e.name=='inspect_project' then
  local r=hrns.decode(e.result)
  assert(#e.result<=1024 and #r.paths>0 and #r.paths<=128 and r.paths_truncated)
  for i,p in ipairs(r.paths) do
   local expected=i==1 and 'README.md' or i==2 and 'candidate.lua'
    or i==3 and 'extension.lua' or string.format('file-%03d.txt',i-4)
   assert(p==expected,'path prefix mismatch')
  end
  local original=string.rep(utf8.char(26085,26412,35486,10,34,92,1),800)
  assert(#r.readme.content>0 and original:sub(1,#r.readme.content)==r.readme.content)
  assert(r.readme.next_byte_offset==#r.readme.content and r.readme.file_bytes==#original and not r.readme.eof)
  inspected=true
 end
end)
hrns.on('before_finish',function()assert(inspected,'inspection did not execute')end)
'''


def seed(root, source):
    root.mkdir(mode=0o700)
    put(root, 'candidate.lua', source); put(root, 'extension.lua', '-- trusted empty initial module\n')
    put(root, 'README.md', README)
    for i in range(150): put(root, f'file-{i:03}.txt', 'unchanged')


def validate(worker, directory, source):
    directory.mkdir(mode=0o700); root=directory/'workspace'; seed(root, source)
    result=invoke(worker,root,directory/'inputs',
        [call('inspect_project',{}),finish('completed',[])],source+'\n'+HOLD+observer(),
        task=dict(version=1,id='validation',invocation_id='one',objective='Frozen independent orientation check.',
                  capabilities=dict(write=False,exec=False)),preset='minimum',
        config=dict(max_requests=2,max_total_tokens=1000,max_subagents=0,tool_output_bytes=1024,
                    lua_memory_bytes=4194304,lua_instructions=1000000))
    if result['exit_code']!=0 or result['result']['status']!='completed' or result['result']['effects']:
        raise ValueError('independent Pi behavior check failed')
    if result['result']['usage']['requests']!=2 or not result['result']['usage']['usage_complete']:
        raise ValueError('validation accounting failed')
    return result


def trial(worker, directory, source, adapter, *, sample, observation):
    directory.mkdir(mode=0o700);root=directory/'workspace';seed(root,source)
    inputs=directory/'inputs';inputs.mkdir(mode=0o700)
    fixture=[call('validate_activate_probe',{}),call('inspect_project',{}),call('observe_probe',{}),finish('partial',[])]
    command=[str(worker),'--root',str(root),'--preset','minimum','--task',str(put(inputs,'task.json',
        dict(version=1,id='resource',invocation_id='one',objective='Frozen offline resource workload.',
             memory=['p'*8000],capabilities=dict(write=True,exec=True)))),
        '--fixture',str(put(inputs,'fixture.json',[reported(m) for m in fixture])),
        '--plugin',str(put(inputs,'probe.lua',HOLD+adapter+'\n'+PARENT+observer())),
        '--config',str(put(inputs,'config.json',dict(max_requests=4,max_subagents=0,max_total_tokens=1000,
            executor_stdio=True,tool_output_bytes=1024,lua_memory_bytes=4194304,lua_instructions=1000000))),
        '--allow-exec','--live-plugin','extension.lua','--candidate-validator',
        str(put(inputs,'validator.json',['/hrns-validator/inspection-check'])),'-p']
    sampler=Sampler(worker) if sample else None
    process=None;started=time.monotonic()
    if sampler:sampler.thread.start()
    try:
        process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                 env={'PATH':os.defpath,'LANG':'C'},start_new_session=True)
        frame=json.loads(bounded_line(process.stdout))
        if frame['type']!='executor_request' or len(frame['request']['argv'])!=2 or frame['request']['argv'][0]!='/hrns-validator/inspection-check':
            raise ValueError('unexpected executor frame')
        request=json.loads(frame['request']['argv'][1])
        if request!=dict(version=1,id=request['id'],source=source):raise ValueError('source identity mismatch')
        observation['validation']=validate(worker,directory/'validation',source)
        receipt=dict(version=1,id=request['id'],source=source,accepted=True,
                     checks=[dict(name='pi_bounded_orientation',passed=True)])
        process.stdin.write((json.dumps(dict(type='executor_response',response=dict(stdout=json.dumps(receipt),
            stderr='',exit_code=0,timed_out=False,truncated=False,cleanup_confirmed=True)))+'\n').encode());process.stdin.flush()
        stdout,stderr=process.communicate(timeout=20)
        if len(stdout)>131072 or len(stderr)>65536:raise ValueError('oversized output')
        put(inputs,'stdout.json',stdout.decode());put(inputs,'stderr.txt',stderr.decode())
        result=json.loads(stdout);observation.update(result=result,exit_code=process.returncode)
        snapshot=json.loads((root/'extension-observation.json').read_text())
        observation['snapshot']=snapshot
        usage=result['usage']
        if (process.returncode!=0 or result['status']!='partial' or usage['requests']!=4 or usage['tokens']!=4
            or not usage['usage_complete'] or usage['unaccounted_requests'] or usage['estimated']
            or result['claimed_changed_paths'] or snapshot['parent_memory']!=['p'*8000]
            or snapshot['budget']['requests_remaining']!=0 or snapshot['live']['epoch']!=1
            or snapshot['plan']!=[dict(id='remaining',description='Parent work remains',status='pending')]
            or snapshot['inspection']['failed'] or (root/'.hrns').exists()
            or (root/'candidate.lua').read_text()!=source or (root/'extension.lua').read_text()!='-- trusted empty initial module\n'
            or (root/'README.md').read_text()!=README):raise ValueError('parent activation/state/usage failed')
        if any((root/f'file-{i:03}.txt').read_text()!='unchanged' for i in range(150)):raise ValueError('project changed')
    finally:
        if process is not None and process.poll() is None:
            for pid in reversed(descendants(process.pid)):
                try:os.kill(pid,signal.SIGKILL)
                except ProcessLookupError:pass
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            process.wait(timeout=3)
        if sampler:observation['memory']=sampler.finish()
        observation['elapsed_seconds_including_holds']=time.monotonic()-started
    if sampler:
        m=observation['memory']
        if m['errors'] or not m['samples'] or len(m['workers'])!=2 or m['peaks']['simultaneous_workers']!=2:
            raise ValueError('worker observation incomplete')
    observation['passed']=True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('worker','candidate','adapter','run-dir'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('worker-sha256','candidate-sha256'):parser.add_argument('--'+name,required=True)
    parser.add_argument('--repetitions',type=int,choices=[1,2,3],required=True);parser.add_argument('--sample',action='store_true')
    args=parser.parse_args();os.umask(0o077)
    def expired(signum,frame):raise TimeoutError('overall probe deadline exceeded')
    signal.signal(signal.SIGALRM,expired);signal.signal(signal.SIGTERM,expired);signal.alarm(90)
    worker=args.worker.resolve(strict=True);candidate=args.candidate.resolve(strict=True)
    if hashlib.sha256(worker.read_bytes()).hexdigest()!=args.worker_sha256 or hashlib.sha256(candidate.read_bytes()).hexdigest()!=args.candidate_sha256:
        raise ValueError('fingerprint mismatch')
    directory=args.run_dir.resolve(strict=True);info=directory.stat()
    if info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:raise ValueError('private owned directory required')
    if args.sample and (platform.system()!='Linux' or not directory.is_relative_to(Path('/dev/shm'))):raise ValueError('Linux tmpfs required')
    path=directory/'report.json'
    if path.exists():raise ValueError('no repeat')
    board=Path('/proc/device-tree/model');board=board.read_text().rstrip('\0') if board.exists() else None
    report=dict(kind='pi_model_produced_inspection_resource_v1',passed=False,real_model_requests=0,sampled=args.sample,
        physical_pi=bool(args.sample and board and board.startswith('Raspberry Pi Zero 2')),board=board,
        worker_sha256=args.worker_sha256,candidate_sha256=args.candidate_sha256,trials=[])
    try:
        for i in range(args.repetitions):
            row=dict(repetition=i,passed=False);report['trials'].append(row)
            trial(worker,directory/f'trial-{i}',candidate.read_text(),args.adapter.read_text(),sample=args.sample,observation=row)
            path.write_text(json.dumps(report,indent=2)+'\n')
        report['passed']=True
    except Exception as error:
        report.update(error_type=type(error).__name__,error=str(error));raise
    finally:
        path.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(passed=report['passed'],report=str(path))))


if __name__=='__main__':main()
