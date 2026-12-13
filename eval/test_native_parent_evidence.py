import copy,json,tempfile,unittest
from pathlib import Path
from native_parent_evidence import verify

POLICIES=Path(__file__).resolve().parent/'evidence/common-openai-parent-policy-20261116/parent-policies.json'
class NativeParentEvidence(unittest.TestCase):
    def seed(self,root,client='hrns'):
        policy=json.loads(POLICIES.read_text())[client]
        values={'budget.json':dict(policy=policy,requests=1,tokens=25,estimated=False,halted=False),
            'request-1.json':dict(request_number=1,model=policy['model'],effort='low',request_profile=policy.get('request_profile','hrns-strict-v1'),
                request_stage='provider_attempt',input_token_bound=None,reservation_mode='soft_estimate',serialized_payload_sha256='a'*64),
            'completion-1.json':dict(request_number=1,model_observation=dict(requested_model=policy['model'],reported_model=policy['model'],reported_model_state='match',matches_requested_model=True)),
            'settlement-1.json':dict(kind='provider_usage_observation_v1',request_number=1,request_total_known=True,usage=dict(input_tokens=20,output_tokens=5,total_tokens=25))}
        for name,value in values.items():(root/name).write_text(json.dumps(value))
        return policy
    def test_both_registered_native_profiles_accept_known_usage_without_sdk(self):
        for client in ('hrns','codex'):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);policy=self.seed(root,client);result=verify(root,policy)
                self.assertTrue(result['verified']);self.assertEqual(result['tokens'],25)
                self.assertEqual(result['reservation_mode'],'soft_estimate')
    def test_missing_wrong_profile_model_or_unknown_usage_refuses(self):
        for kind in ('missing','profile','model','total','stage','extra','halted_absent','halted_true'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);policy=self.seed(root)
                if kind=='missing':(root/'settlement-1.json').unlink()
                elif kind=='extra':(root/'completion-2.json').write_bytes((root/'completion-1.json').read_bytes())
                else:
                    name='request-1.json' if kind in ('profile','stage') else 'completion-1.json' if kind=='model' else 'budget.json'
                    p=root/name;d=json.loads(p.read_text())
                    if kind=='profile':d['request_profile']='unregistered'
                    elif kind=='stage':d['request_stage']='prepared_only'
                    elif kind=='model':d['model_observation']['matches_requested_model']=False
                    elif kind=='halted_absent':del d['halted']
                    elif kind=='halted_true':d['halted']=True
                    else:d['tokens']=26
                    p.write_text(json.dumps(d))
                self.assertFalse(verify(root,policy)['verified'])
    def test_changed_registered_grant_is_not_inferred_from_actual_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);policy=self.seed(root);changed=copy.deepcopy(policy);changed['max_requests']=100
            self.assertFalse(verify(root,changed)['verified']);self.assertFalse(verify(root,None)['verified'])

if __name__=='__main__':unittest.main()
