import copy
import unittest
from probe_clients import grade


class LiveProbeGrade(unittest.TestCase):
    def test_tool_result_and_final_answer_required_and_opaque_reasoning_checked(self):
        reasoning=dict(type='reasoning',encrypted_content='opaque',summary=[])
        calls=[dict(request=dict(input=[dict(role='user',content='read file')]),response=dict(output=[
            reasoning,dict(type='function_call',call_id='c',name='read')])),
            dict(request=dict(input=[reasoning,dict(type='function_call_output',call_id='c',output='MARK')]),
                 response=dict(output=[dict(type='message',content=[dict(type='output_text',text='MARK')])]))]
        result=dict(exit_code=0,status='exited')
        self.assertTrue(grade(calls,'MARK',result)['passed'])
        for mutation in ['missing_result','wrong_id','missing_reasoning','missing_answer','timeout','leaked_marker']:
            altered=copy.deepcopy(calls);outcome=dict(result)
            if mutation=='missing_result':altered[1]['request']['input'].pop()
            elif mutation=='wrong_id':altered[1]['request']['input'][1]['call_id']='other'
            elif mutation=='missing_reasoning':altered[1]['request']['input'].pop(0)
            elif mutation=='missing_answer':altered[1]['response']['output']=[]
            elif mutation=='timeout':outcome['status']='timeout'
            else:altered[0]['request']['input'][0]['content']='MARK'
            with self.subTest(mutation=mutation):self.assertFalse(grade(altered,'MARK',outcome)['passed'])
        self.assertFalse(grade([],'MARK',result)['passed'])


if __name__=='__main__':unittest.main()
