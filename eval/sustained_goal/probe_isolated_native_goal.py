"""Native lifecycle through Seatbelt/Responses/grades; synthetic inference only."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from checkpoint import capture
from delivery import events
from gateway import Gateway
from goal_continuation import GoalContinuation,NEUTRAL
from goal_pilot import drive_goal,goal_admission
from grade_checkpoint import evaluate
from isolation import CandidateSandbox
from native_goal import NativeGoalAdapter,READER_ID
from unix_gateway import UnixGateway

ROOT=Path(__file__).resolve().parents[2]


def run(output,binary):
    output=output.resolve();output.mkdir();requests=[]
    cache=Path.home()/'Library/Caches/agent-worktrees/hrns/native-goal-isolation-20261111'
    cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='qualification-',dir=cache) as temporary, tempfile.TemporaryDirectory(prefix='hrns-ngq-',dir='/tmp') as sockets:
        root=Path(temporary);workspace=root/'workspace'
        shutil.copytree(ROOT/'eval/sustained_goal/task-development-native-goal/seed',workspace)
        def upstream(path,body):
            requests.append(dict(path=path,body=body))
            resumed=NEUTRAL in json.dumps(body)
            args=dict(finish='Synthetic claim only; business implementation remains absent.')
            if not resumed:args['finish_status']='partial'
            action=dict(type='function_call',id=f'fc_{len(requests)}',call_id=f'call_{len(requests)}',namespace='hrns',
                name='plan',arguments=json.dumps(args),status='completed')
            reply=dict(id=f'resp_{len(requests)}',model=body['model'],status='completed',output=[action],
                usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))
            return 200,'text/event-stream',events(reply)
        cap=dict(tokens=6000000,micro_usd=10000000,requests=8)
        prices=dict(input=440000,cached=44000,cache_write=550000,cache_write_12h=1100000,output=1650000)
        gateway=Gateway(output/'gateway',output/'wallet.sqlite',prices,cap,cap,'native','gpt-6-luna',1050000,8192,upstream)
        unix=UnixGateway(Path(sockets)/'budget.sock',gateway);threads=[]
        for server in [gateway,unix]:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
        adapter=None
        try:
            adapter=NativeGoalAdapter('hrns',binary,workspace,root/'adapter',f'http://127.0.0.1:{gateway.server_port}/v1',
                'gpt-6-luna',responses_profile=True,native_socket=Path(sockets)/'budget.sock',max_output=8192,
                max_tokens=6000000,goal_plugin=ROOT/'examples/goal.lua')
            boundary=CandidateSandbox(adapter,output/'candidate.sb')
            adapter.command_wrapper=boundary.wrap
            canary='PRIVATE_GRADE_FEEDBACK_MUST_NOT_REACH_CANDIDATE'
            secret=output/'private-grade-marker';secret.write_text(canary)
            denied=subprocess.run(boundary.wrap(['/bin/cat',str(secret)]),capture_output=True,text=True,timeout=10)
            (output/'parent-marker-denial.json').write_text(json.dumps(dict(returncode=denied.returncode,stdout=denied.stdout,stderr=denied.stderr),indent=2)+'\n')
            assert denied.returncode!=0 and canary not in denied.stdout
            args=dict(directory=output/'controller',adapter=adapter,goal_id='sustained',goal='SCRIPTED_NATIVE_LIFECYCLE_QUALIFICATION',
                started_at=time.monotonic(),wall_seconds=120,max_invocations=3,
                admission_guard=lambda:goal_admission(gateway.wallet,'native'),guard_id='synthetic-same-wallet-v1',
                claim_reader=adapter.read_goal_claim,claim_reader_id=READER_ID)
            observations=[]
            def observe(index):
                destination=output/f'checkpoint-{index}';capture(workspace,adapter.private,destination)
                verdict=evaluate(destination,3,output/f'grade-{index}')
                observations.append(verdict)
                shutil.copyfile(workspace/'.hrns/sustained.json',output/f'session-{index}.json')
                return verdict
            result=drive_goal(lambda:GoalContinuation(**args),time.monotonic,25,observe,
                lambda value:(output/'progress.json').write_text(json.dumps(value,indent=2)+'\n'))
            assert result['status']=='claimed_completed' and result['goal_accepted'] is False,result
            assert len(observations)==2 and all(v['status']=='graded' and not v['grade_pass'] for v in observations)
            assert len(requests)==3 and canary not in json.dumps(requests)
            wallet=gateway.wallet()
            try:usage=wallet.totals();assert usage['requests']==3 and usage['tokens']==75
            finally:wallet.close()
            report=dict(status='passed',drive_result=result,observations=observations,usage=usage,
                synthetic_requests=3,real_model_requests=0,parent_marker_denied=True,
                scope='Seatbelt allows fixed policy and native session; real independent stub grades fail; no feedback or autonomous work.')
            (output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
        finally:
            (output/'requests.json').write_text(json.dumps(requests,indent=2)+'\n')
            if adapter is not None:shutil.copytree(adapter.private,output/'adapter',ignore=shutil.ignore_patterns('*.sock'))
            gateway.seal_and_drain(5)
            for server in [unix,gateway]:server.shutdown();server.server_close()
            for thread in threads:thread.join(timeout=2)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--binary',type=Path,required=True)
    args=parser.parse_args();print(json.dumps(run(args.output,args.binary),indent=2))
