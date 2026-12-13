"""Sticky authority queue transitions; real native CLI, no inference."""
import copy
import hashlib
import unittest
import test_native_coordinator_queue as controls
canonical=controls.canonical


class NativeCoordinatorJobsTests(unittest.TestCase):
    save_registry=controls.NativeCoordinatorQueueTests.save_registry
    envelope=controls.NativeCoordinatorQueueTests.envelope
    setUp=controls.NativeCoordinatorQueueTests.setUp
    execute=controls.NativeCoordinatorQueueTests.execute
    call=controls.NativeCoordinatorQueueTests.call
    publish=controls.NativeCoordinatorQueueTests.publish
    record=controls.NativeCoordinatorQueueTests.record

    def snapshot(self):
        return dict(authority_version=2,version=1,workspace_id='workspace',root='/nodes/a',
            node_bindings={'node-a':'/nodes/a','node-b':'/nodes/b'},owner_generation=1,
            recovery=dict(owner_node_id='node-a',owner_generation=1),
            request_budget=dict(version=2,limit=100,reserved=0,granted=0,refunded=0,settled_calls=0,legacy_unreserved=False,
                semantics='whole_invocation_grants_native_returned_unused_refund'),
            token_budget=dict(version=1,limit=1000,reserved=0,granted=0,refunded=0,settled_tokens=0,overshoot=0,legacy_unreserved=False,
                semantics='whole_invocation_token_threshold_grants'),jobs=[dict(id='task',prompt='bounded task',
                status='queued',enqueued_at=1,automatic_replay=False)])

    def claimed(self,state):
        result=copy.deepcopy(state);job=result['jobs'][0]
        spec={k:v for k,v in job.items() if k!='status'}
        invocation=hashlib.sha256(canonical(dict(version=1,workspace_id='workspace',job_id=job['id'],spec=spec))).hexdigest()
        job.update(status='running',invocation_id=invocation,owner_node_id='node-a',owner_generation=1,
            owner_pid=123,owner_epoch='a'*64,session='queue-task',started_at=2,request_grant=dict(main=10,decision=0),token_grant=100)
        result['request_budget'].update(reserved=10,granted=10)
        result['token_budget'].update(reserved=100,granted=100)
        return result

    def test_queued_claim_completion_and_terminal_history_cannot_rewind(self):
        queued=self.snapshot();self.publish(queued,'queued')
        running=self.claimed(queued);self.publish(running,'claim',1)
        complete=copy.deepcopy(running);complete['jobs'][0].update(status='returned',ended_at=3,response='verified native return')
        self.publish(complete,'result',2);before=self.record().read_bytes()
        for change in (queued,running,dict(complete,jobs=[])):
            self.publish(change,'rewind',3,accepted=False)
            self.assertEqual(self.record().read_bytes(),before)
        opaque=dict(padding='downgrade');self.publish(opaque,'downgrade',3,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)

    def test_claim_identity_spec_and_already_executed_new_job_are_refused(self):
        queued=self.snapshot();self.publish(queued,'queued');running=self.claimed(queued)
        invalid=[]
        for field,value in [('invocation_id','b'*64),('owner_node_id','node-b'),('owner_generation',2),('prompt','changed task')]:
            candidate=copy.deepcopy(running);candidate['jobs'][0][field]=value;invalid.append(candidate)
        fake=copy.deepcopy(queued);fake['jobs'].append(dict(running['jobs'][0],id='fabricated'));invalid.append(fake)
        for candidate in invalid:self.publish(candidate,'invalid',1,accepted=False)
        self.publish(running,'claim',1);before=self.record().read_bytes()
        for field,value in [('owner_epoch','b'*64),('session','new-session'),('request_grant',dict(main=20,decision=0))]:
            candidate=copy.deepcopy(running);candidate['jobs'][0][field]=value
            self.publish(candidate,'changed-claim',2,accepted=False);self.assertEqual(self.record().read_bytes(),before)

    def test_takeover_preserves_old_claim_as_unknown_without_self_asserted_completion(self):
        queued=self.snapshot();self.publish(queued,'queued');running=self.claimed(queued);self.publish(running,'claim',1)
        self.call('release',generation=1,token=self.grant['token'])
        second=self.call('acquire','node-b',lease_ms=60000,minimum_generation=0)[0]['result']
        takeover=copy.deepcopy(running);takeover.update(root='/nodes/b',owner_generation=2,
            recovery=dict(owner_node_id='node-b',owner_generation=2))
        self.publish(takeover,'takeover',2,node='node-b',grant=second,accepted=False)
        complete=copy.deepcopy(takeover);complete['jobs'][0].update(status='returned',ended_at=3,response='verified native return')
        self.publish(complete,'takeover',2,node='node-b',grant=second,accepted=False)
        unknown=copy.deepcopy(takeover);unknown['jobs'][0].update(status='unknown',ended_at=3,effects_may_have_occurred=True,
            reason='owner lost; do not replay')
        forged=copy.deepcopy(unknown);forged['jobs'][0]['pipeline_reports']=['forged/report.json']
        self.publish(forged,'takeover',2,node='node-b',grant=second,accepted=False)
        self.publish(unknown,'takeover',2,node='node-b',grant=second)
        before=self.record().read_bytes()
        self.publish(complete,'late-result',3,node='node-b',grant=second,accepted=False)
        self.publish(unknown,'old-owner',3,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
        self.assertEqual(self.call('queue_read','node-b')[1],canonical(unknown))

    def test_schema_owner_binding_and_queued_metadata_validation_precede_commit(self):
        original=self.record().read_bytes()
        invalid=[]
        for field,value in [('authority_version',3),('workspace_id','other'),('owner_generation',2),('root','/nodes/b')]:
            state=self.snapshot();state[field]=value;invalid.append(state)
        for field,value in [('prompt',''),('automatic_replay',True),('pipeline_reports',['fake/report.json']),('status','returned')]:
            state=self.snapshot();state['jobs'][0][field]=value;invalid.append(state)
        state=self.snapshot();state['jobs'].append(copy.deepcopy(state['jobs'][0]));invalid.append(state)
        for state in invalid:
            self.publish(state,'bad',accepted=False);self.assertEqual(self.record().read_bytes(),original)
        self.publish(self.snapshot(),'valid')
        state=self.snapshot();state['jobs'][0]['pipeline_reports']=['fake/report.json']
        before=self.record().read_bytes();self.publish(state,'fabricated-after-enqueue',1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)

    def interrupted_completion(self,status):
        queued=self.snapshot();self.publish(queued,'queued');running=self.claimed(queued);self.publish(running,'claim',1)
        result=copy.deepcopy(running);result['jobs'][0].update(status=status,ended_at=3,error='native execution stopped')
        self.publish(result,'missing-uncertainty',2,accepted=False)
        result['jobs'][0]['effects_may_have_occurred']=True
        self.publish(result,'interrupted',2)
        self.assertEqual(self.call('queue_read')[1],canonical(result))

    def test_running_cancelled_completion_preserves_possible_effects(self):
        self.interrupted_completion('cancelled')

    def test_running_failed_completion_preserves_possible_effects(self):
        self.interrupted_completion('failed')

    def test_unclaimed_cancellation_does_not_invent_execution_identity(self):
        queued=self.snapshot();self.publish(queued,'queued')
        cancelled=copy.deepcopy(queued);cancelled['jobs'][0].update(status='cancelled',ended_at=2,reason='cancelled before claim')
        self.publish(cancelled,'cancel',1)
        self.assertNotIn('invocation_id',cancelled['jobs'][0])
        self.assertEqual(self.call('queue_read')[1],canonical(cancelled))

    def test_typed_node_paths_cannot_change_with_a_snapshot_update(self):
        state=self.snapshot();self.publish(state,'bound');before=self.record().read_bytes()
        state['node_bindings']['node-a']='/other';state['root']='/other'
        self.publish(state,'rebind',1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)

    def test_opaque_snapshot_cannot_be_implicitly_promoted_to_executable_history(self):
        self.publish(dict(jobs=[]),'opaque');before=self.record().read_bytes()
        self.publish(self.snapshot(),'promote',1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)
