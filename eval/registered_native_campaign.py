"""One-shot, pushed four-client native qualification or repeated campaign.
The original v2 60-cell registration cannot be executed through this entry point.
"""
import argparse,hashlib,json,os
from pathlib import Path
from native_coding_campaign import _control
from native_coding_trial import _execute
from registered_four_client_comparison import NATIVE_KIND,NATIVE_REPEATED_KIND,NATIVE_KINDS,PROTOCOL_KIND,prepare,verify


def checked(path):
    plan,status=verify(Path(path))
    if plan['kind'] not in NATIVE_KINDS:raise ValueError('new native campaign registration required')
    if status['registration_gates_clear'] is not True:raise ValueError('registration or provider usage hold remains active')
    return plan


def run(path,output):
    path=Path(path).resolve();output=Path(output).resolve()
    plan=checked(path)
    if output.exists():raise ValueError('new output directory required')
    # A registration has one invocation, including failed/inconclusive attempts.
    # Retain this intent on crashes; a new output path never authorizes a retry.
    claim=path.parent/'native-execution-claim.json'
    descriptor=os.open(claim,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'w') as stream:
        json.dump(dict(plan_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),output=str(output)),stream)
        stream.write('\n');stream.flush();os.fsync(stream.fileno())
    parent=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(parent)
    finally:os.close(parent)
    def unchanged():return checked(path)==plan
    return _control(plan,plan['order'],output,verify=unchanged,executor=_execute,mode='live')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--prepare-protocol',type=Path);actions.add_argument('--prepare-repeated',type=Path);actions.add_argument('--prepare',type=Path);actions.add_argument('--check',type=Path);actions.add_argument('--run',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--selected-connection',action='store_true');parser.add_argument('--build-record',type=Path);parser.add_argument('--parent-policy',type=Path);args=parser.parse_args()
    if args.selected_connection and args.prepare_repeated is None and args.prepare_protocol is None:parser.error('--selected-connection belongs to --prepare-repeated or --prepare-protocol')
    if (args.build_record is not None or args.parent_policy is not None) and args.prepare_repeated is None and args.prepare_protocol is None:
        parser.error('build/policy overrides belong to --prepare-repeated or --prepare-protocol')
    if args.output is not None and args.run is None:parser.error('--output belongs to --run')
    if args.prepare_protocol:
        p=prepare(args.prepare_protocol,kind=PROTOCOL_KIND,build_record=args.build_record,parent_policy=args.parent_policy,selected_connection=args.selected_connection)
        print(json.dumps(dict(planned_trials=len(p['order']),execution_hold=p['execution_hold'],external_model_requests=0)))
    elif args.prepare or args.prepare_repeated:
        p=prepare(args.prepare_repeated,kind=NATIVE_REPEATED_KIND,build_record=args.build_record,parent_policy=args.parent_policy,selected_connection=args.selected_connection) if args.prepare_repeated else prepare(args.prepare,kind=NATIVE_KIND)
        print(json.dumps(dict(planned_trials=len(p['order']),execution_hold=p['execution_hold'],external_model_requests=0)))
    elif args.check:
        p,s=verify(args.check)
        if p['kind'] not in NATIVE_KINDS:raise ValueError('new native campaign registration required')
        print(json.dumps(dict(s,live_entrypoint_available=True,execution_allowed=s['registration_gates_clear'])))
    else:
        if args.output is None:parser.error('--run requires --output')
        result=run(args.run,args.output)
        print(json.dumps(dict(executed_slots=result['executed_slots'],stopped=result['stopped'],general_rank_established=False)))
