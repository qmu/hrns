"""Optional evaluator rendezvous for native tools; no filesystem-effect claim.

The single-threaded gateway parks acknowledged potential mutations before
inference. An external supervisor checks authoritative files and either continues
that exact request or discards it before restarting the client.
"""
import hashlib
import time

from auth import AuthError
from gateway_processor import api_error, REQUEST_FAILURE
from recovery_barrier import RecoveryBarrier


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def acknowledgements(request):
    calls, outputs, paired = {}, set(), []
    for item in request.get('input', []):
        if not isinstance(item, dict):continue
        identifier=item.get('call_id')
        if not isinstance(identifier,str) or not identifier.isascii() or not 1<=len(identifier)<=256:continue
        if item.get('type')=='function_call' and item.get('name') in ('patch','shell','execute','subagent'):
            arguments=item.get('arguments')
            if not isinstance(arguments,str):continue
            if identifier in calls:raise ValueError('ambiguous native acknowledgement')
            calls[identifier]=digest(arguments)
        elif item.get('type')=='function_call_output' and identifier in calls:
            output=item.get('output')
            if not isinstance(output,str):continue
            if identifier in outputs:raise ValueError('duplicate native acknowledgement')
            outputs.add(identifier)
            paired.append((identifier,calls[identifier],digest(output)))
    return paired


class NativeRecoveryBarrier:
    def __init__(self, processor, validate, store, timeout):
        if type(timeout) is not int or not 1<=timeout<=900:
            raise ValueError('invalid native barrier timeout')
        if any(store.directory.glob('native-recovery-*.json')):
            raise ValueError('fresh native barrier directory required')
        self.processor,self.validate,self.store,self.timeout=processor,validate,store,timeout
        self.seen,self.ticket,self.closed={},0,False

    def __call__(self, request):
        if self.closed:return RecoveryBarrier.failure()
        try:
            self.validate(request)
            paired=acknowledgements(request)
            for identifier,args,output in paired:
                if identifier in self.seen and self.seen[identifier]!=(args,output):
                    raise ValueError('changed native acknowledgement')
            fresh=[row for row in paired if row[0] not in self.seen]
            if len(self.seen)+len(fresh)>4096 or (fresh and self.ticket>=128):
                raise ValueError('native barrier capacity exceeded')
        except (AuthError,ValueError,TypeError,KeyError):
            self.closed=True
            return 400,api_error(REQUEST_FAILURE),'application/json'
        if not fresh:return self.processor(request)
        self.ticket+=1
        self.closed=True  # Any exception, expiry or invalid release stays closed.
        ticket=self.ticket
        record=dict(ticket=ticket,status='waiting',acknowledgements=[dict(
            call_id_sha256=digest(identifier),arguments_sha256=args,output_sha256=output)
            for identifier,args,output in fresh])
        path=f'native-recovery-{ticket}.json'
        self.store.save(path,record)
        deadline=time.monotonic()+self.timeout
        while time.monotonic()<deadline:
            release=self.store.load(f'native-recovery-release-{ticket}.json')
            if release is not None:
                if (not isinstance(release,dict) or type(release.get('ticket')) is not int
                        or (release!={'ticket':ticket,'action':'continue'}
                            and release!={'ticket':ticket,'action':'discard'})):
                    record['status']='invalid_release';self.store.save(path,record)
                    return RecoveryBarrier.failure()
                if release['action']=='discard':
                    record['status']='discarded';self.store.save(path,record)
                    return RecoveryBarrier.failure()
                for identifier,args,output in fresh:self.seen[identifier]=(args,output)
                record['status']='continued';self.store.save(path,record)
                self.closed=False
                return self.processor(request)
            time.sleep(.01)
        record['status']='expired';self.store.save(path,record)
        return RecoveryBarrier.failure()
