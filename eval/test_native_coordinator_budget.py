"""Finite authority reservation/settlement controls. Synthetic parent receipts only."""
import copy
import hashlib
import json
import unittest
import test_native_coordinator_jobs as jobs
canonical=jobs.canonical


class NativeCoordinatorBudgetTests(unittest.TestCase):
    save_registry=jobs.NativeCoordinatorJobsTests.save_registry
    envelope=jobs.NativeCoordinatorJobsTests.envelope
    setUp=jobs.NativeCoordinatorJobsTests.setUp
    execute=jobs.NativeCoordinatorJobsTests.execute
    call=jobs.NativeCoordinatorJobsTests.call
    publish=jobs.NativeCoordinatorJobsTests.publish
    record=jobs.NativeCoordinatorJobsTests.record
    snapshot=jobs.NativeCoordinatorJobsTests.snapshot
    claimed=jobs.NativeCoordinatorJobsTests.claimed

    def claim_next(self,state,index=1,node='node-a',generation=1):
        result=copy.deepcopy(state);job=result['jobs'][index]
        spec={k:v for k,v in job.items() if k!='status'}
        invocation=hashlib.sha256(canonical(dict(version=1,workspace_id='workspace',job_id=job['id'],spec=spec))).hexdigest()
        job.update(status='running',invocation_id=invocation,owner_node_id=node,owner_generation=generation,
            owner_pid=456,owner_epoch='b'*64,session='queue-next',started_at=4,request_grant=dict(main=10,decision=0),token_grant=100)
        return result

    def extra_job(self,state):
        state['jobs'].append(dict(id='next',prompt='next bounded task',status='queued',enqueued_at=1,automatic_replay=False))

    def usage(self,tokens,estimated=False,complete=True,requests=4):
        return dict(scope='worker_process',requests=requests,tokens=tokens,unaccounted_requests=0,
            terminal_token_overshoot=max(tokens-100,0),decision_calls=0,decision_tokens=0,
            estimated=estimated,usage_complete=complete)

    def start(self,state=None):
        state=state or self.snapshot();self.publish(state,'enqueue')
        running=self.claimed(state);self.publish(running,'claim',1);return running

    def test_claim_requires_exact_reservation_and_budget_fields_cannot_reset(self):
        state=self.snapshot();self.publish(state,'enqueue');running=self.claimed(state);before=self.record().read_bytes()
        for key,field,value in [('request_budget','reserved',0),('request_budget','granted',0),
                ('token_budget','reserved',0),('token_budget','refunded',100),('token_budget','settled_tokens',1)]:
            candidate=copy.deepcopy(running);candidate[key][field]=value
            self.publish(candidate,'fabricated',1,accepted=False);self.assertEqual(self.record().read_bytes(),before)
        self.publish(running,'claim',1)
        read=self.call('queue_read')[1];self.assertEqual(read,canonical(running))

    def test_takeover_keeps_unknown_reservations_and_blocks_second_claim(self):
        state=self.snapshot();state['request_budget']['limit']=10;state['token_budget']['limit']=100
        self.extra_job(state);running=self.start(state)
        self.call('release',generation=1,token=self.grant['token'])
        grant=self.call('acquire','node-b',lease_ms=60000,minimum_generation=0)[0]['result']
        unknown=copy.deepcopy(running);unknown.update(root='/nodes/b',owner_generation=2,recovery=dict(owner_node_id='node-b',owner_generation=2))
        unknown['jobs'][0].update(status='unknown',ended_at=3,effects_may_have_occurred=True)
        self.publish(unknown,'takeover',2,node='node-b',grant=grant);before=self.record().read_bytes()
        reset=copy.deepcopy(unknown);reset['request_budget'].update(granted=0,reserved=0);reset['token_budget'].update(granted=0,reserved=0)
        self.publish(reset,'refund-unknown',3,node='node-b',grant=grant,accepted=False)
        second=self.claim_next(unknown,node='node-b',generation=2)
        second['request_budget'].update(granted=20,reserved=20);second['token_budget'].update(granted=200,reserved=200)
        self.publish(second,'second-claim',3,node='node-b',grant=grant,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)

    def test_native_return_refunds_exact_unused_allowance_once_and_reuses_remaining_budget(self):
        state=self.snapshot();state['request_budget']['limit']=14;state['token_budget']['limit']=140
        self.extra_job(state);running=self.start(state)
        result=copy.deepcopy(running);job=result['jobs'][0]
        job.update(status='returned',ended_at=3,response='done',usage=self.usage(40),
            request_settlement=dict(main_calls=4,decision_calls=0,unused_refunded=6,source='native_provider_counters'),
            token_settlement=dict(measured_tokens=40,unused_refunded=60,refund_allowed=True,terminal_overshoot=0,source='native_provider_usage'))
        result['request_budget'].update(reserved=4,refunded=6,settled_calls=4)
        result['token_budget'].update(reserved=40,refunded=60,settled_tokens=40)
        receipt=self.publish(result,'settlement',2)[0]['result'];before=self.record().read_bytes()
        self.assertEqual(self.publish(result,'settlement',2)[0]['result'],receipt);self.assertEqual(self.record().read_bytes(),before)
        second=self.claim_next(result);second['request_budget'].update(reserved=14,granted=20)
        second['token_budget'].update(reserved=140,granted=200)
        self.publish(second,'next-claim',3)
        self.assertEqual(self.call('queue_read')[1],canonical(second))

    def unmeasured_return(self,estimated,complete):
        running=self.start();result=copy.deepcopy(running);job=result['jobs'][0]
        job.update(status='returned',ended_at=3,response='spent only five tokens',usage=self.usage(5,estimated,complete),
            token_settlement=dict(measured_tokens=None,unused_refunded=0,refund_allowed=True,terminal_overshoot=0,source='native_provider_usage'))
        forged=copy.deepcopy(result);forged['jobs'][0]['token_settlement'].update(measured_tokens=5,unused_refunded=95)
        forged['token_budget'].update(reserved=5,refunded=95,settled_tokens=5)
        self.publish(forged,'unverified-refund',2,accepted=False)
        self.publish(result,'no-refund',2)
        self.assertEqual(self.call('queue_read')[1],canonical(result))

    def test_estimated_tokens_never_refund_from_report_text(self):self.unmeasured_return(True,True)
    def test_incomplete_usage_never_refunds(self):self.unmeasured_return(False,False)

    def test_terminal_token_overshoot_is_recorded_then_prevents_new_dispatch(self):
        state=self.snapshot();state['token_budget']['limit']=100;self.extra_job(state);running=self.start(state)
        result=copy.deepcopy(running);result['jobs'][0].update(status='returned',ended_at=3,response='terminal response',usage=self.usage(130),
            token_settlement=dict(measured_tokens=130,unused_refunded=0,refund_allowed=True,terminal_overshoot=30,source='native_provider_usage'))
        result['token_budget'].update(reserved=130,granted=130,settled_tokens=130,overshoot=30)
        self.publish(result,'overshoot',2);before=self.record().read_bytes()
        second=self.claim_next(result);second['request_budget'].update(reserved=20,granted=20)
        second['token_budget'].update(reserved=230,granted=230)
        self.publish(second,'after-overshoot',3,accepted=False);self.assertEqual(self.record().read_bytes(),before)

    def test_failed_measured_usage_does_not_refund_reserved_allowance(self):
        running=self.start();result=copy.deepcopy(running)
        result['jobs'][0].update(status='failed',ended_at=3,error='worker failed',effects_may_have_occurred=True,
            usage=self.usage(40),token_settlement=dict(measured_tokens=40,unused_refunded=0,refund_allowed=False,
                terminal_overshoot=0,source='native_provider_usage'))
        result['token_budget']['settled_tokens']=40
        forged=copy.deepcopy(result);forged['jobs'][0]['token_settlement'].update(unused_refunded=60,refund_allowed=True)
        forged['token_budget'].update(reserved=40,refunded=60)
        self.publish(forged,'failed-refund',2,accepted=False)
        self.publish(result,'failed-obligation',2)
        self.assertEqual(self.call('queue_read')[1],canonical(result))

    def test_lowered_ceiling_preserves_already_issued_obligations(self):
        running=self.start();lower=copy.deepcopy(running)
        lower['request_budget']['limit']=1;lower['token_budget']['limit']=1
        self.publish(lower,'lower',2)
        self.assertEqual(self.call('queue_read')[1],canonical(lower))

    def test_limits_cannot_increase_disable_or_lose_history(self):
        state=self.snapshot();self.publish(state,'enqueue');before=self.record().read_bytes()
        for key,field,value in [('request_budget','limit',101),('token_budget','limit',1001),
                ('request_budget','limit',0),('token_budget','limit',0),('request_budget','legacy_unreserved',True)]:
            candidate=copy.deepcopy(state);candidate[key][field]=value
            self.publish(candidate,'change-limit',1,accepted=False);self.assertEqual(self.record().read_bytes(),before)
        missing=copy.deepcopy(state);missing.pop('request_budget')
        self.publish(missing,'missing-ledger',1,accepted=False)
        archived=copy.deepcopy(state);archived['archived_jobs']=1
        self.publish(archived,'invent-archive',1,accepted=False)
        legacy=copy.deepcopy(state);legacy['authority_version']=1
        self.publish(legacy,'legacy-write',1,accepted=False)
        lower=copy.deepcopy(state);lower['request_budget']['limit']=10;lower['token_budget']['limit']=100
        self.publish(lower,'lower',1)

    def test_legacy_v1_history_is_read_only_and_never_acquires_fresh_zero_budgets(self):
        state=self.snapshot();self.publish(state,'initial')
        legacy=copy.deepcopy(state);legacy['authority_version']=1
        legacy.pop('request_budget');legacy.pop('token_budget')
        # Explicit prior-version private fixture, with its original snapshot digest.
        record=json.loads(self.record().read_bytes());record['payload']=legacy
        digest=hashlib.sha256(canonical(legacy)).hexdigest();record['payload_sha256']=digest
        record['receipts']['initial']['payload_sha256']=digest
        self.record().write_bytes(canonical(record));before=self.record().read_bytes()
        self.assertEqual(self.call('queue_read')[1],canonical(legacy))
        self.publish(state,'implicit-upgrade',1,accepted=False)
        self.publish(legacy,'legacy-write',1,accepted=False)
        self.assertEqual(self.record().read_bytes(),before)

    def test_counterfeit_settlements_and_arithmetic_overflow_never_commit(self):
        running=self.start();before=self.record().read_bytes()
        result=copy.deepcopy(running);result['jobs'][0].update(status='returned',ended_at=3,response='done')
        for source,used,refund in [('model_report',4,6),('native_provider_counters',11,0),('native_provider_counters',4,7)]:
            candidate=copy.deepcopy(result);candidate['jobs'][0]['request_settlement']=dict(main_calls=used,decision_calls=0,
                unused_refunded=refund,source=source)
            candidate['request_budget'].update(reserved=10-refund,refunded=refund,settled_calls=used)
            self.publish(candidate,'forged',2,accepted=False);self.assertEqual(self.record().read_bytes(),before)
        # A new claim's extra decision allowance must not wrap the global sum.
        self.extra_job(running);overflow=self.claim_next(running)
        overflow['jobs'][1]['request_grant']['decision']=2**64-1
        overflow['request_budget'].update(reserved=20,granted=20);overflow['token_budget'].update(reserved=200,granted=200)
        self.publish(overflow,'overflow',2,accepted=False);self.assertEqual(self.record().read_bytes(),before)
