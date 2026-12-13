import tempfile,unittest
from pathlib import Path
from run_native_messages_live import grade
class FrozenGrade(unittest.TestCase):
 def test_actual_receipts_order_artifact_and_exact_final_marker_are_all_required(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);plan=dict(seed='public marker\n',source_marker='public marker',completion_marker='DONE')
   for name in ['SOURCE.txt','RESULT.txt']:(root/name).write_text(plan['seed'])
   def use(identity,name,path):return dict(type='assistant',message=dict(content=[dict(type='tool_use',id=identity,name='mcp__hrns_eval__'+name,input=dict(path=path))]))
   def receipt(identity,text):return dict(type='user',message=dict(content=[dict(type='tool_result',tool_use_id=identity,content=[dict(type='text',text=text)])]))
   rows=[use('1','read','SOURCE.txt'),receipt('1','1: public marker'),use('2','write','RESULT.txt'),receipt('2','{"written":"RESULT.txt"}'),use('3','read','RESULT.txt'),receipt('3','1: public marker'),dict(type='result',is_error=False,result='DONE')]
   self.assertTrue(grade(rows,root,plan)['accepted'])
   self.assertFalse(grade(rows[:-1]+[dict(type='result',is_error=False,result='Almost DONE')],root,plan)['accepted'])
   self.assertFalse(grade([r for i,r in enumerate(rows) if i!=5],root,plan)['accepted'])
   self.assertFalse(grade(rows+[use('4','write','SOURCE.txt')],root,plan)['accepted'])
   (root/'RESULT.txt').write_text('wrong\n');self.assertFalse(grade(rows,root,plan)['accepted'])
if __name__=='__main__':unittest.main()
