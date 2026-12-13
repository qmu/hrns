"""Independent lexical examples; parsed source is never executed."""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).parent
@unittest.skipUnless(os.environ.get('HRNS_TS_PARSER'),'explicit pinned parser qualification')
class TypeScriptLines(unittest.TestCase):
 def count(self,text,path='fixture.ts'):
  r=subprocess.run(['node',str(P/'typescript.cjs')],input=json.dumps(dict(path=path,source=text))+'\n',capture_output=True,text=True,timeout=10,check=True)
  return json.loads(r.stdout)
 def test_comments_jsdoc_and_blank_lines_do_not_become_code(self):
  self.assertEqual(self.count('// comment\n/** doc\n * more doc\n */\n\nconst value = 1; // tail\n')['lines'],[6])
  self.assertEqual(self.count('/* only\n comment */\n')['all_token_lines'],0)
 def test_literals_keep_comment_shaped_text_and_nonblank_interior_lines(self):
  text='const url="https://example.invalid//x";\nconst value=`first\n\n// literal data\nlast`;\nconst re=/a\\/\\/b/;\n'
  self.assertEqual(self.count(text)['lines'],[1,2,4,5,6])
 def test_tsx_text_and_template_expressions_are_not_comment_trivia(self):
  self.assertEqual(self.count('const view=<div>\n// visible text\n{`item ${1}`}\n</div>;\n','fixture.tsx')['lines'],[1,2,3,4])
 def test_inline_tests_are_retained_and_counted_text_is_not_executed(self):
  self.assertEqual(self.count('process.exit(99);\nif(import.meta.vitest){\n test("x",()=>{});\n}\n')['lines'],[1,2,3,4])
 def test_crlf_unicode_parse_failure_and_unsupported_language(self):
  self.assertEqual(self.count('// 雪\r\nconst 雪=1;\r\n')['lines'],[2])
  self.assertEqual(self.count('const value = ;')['status'],'parse_error')
  self.assertEqual(self.count('return 1','fixture.lua')['status'],'unsupported_input')
 def test_frozen_archive_hashes_and_unsupported_files_prevent_complete_totals(self):
  from .monorepo import inventory
  from .typescript_inventory import measure
  base=Path.home()/'Library/Caches/agent-worktrees/hrns/source-footprint/fixtures';base.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=base) as d:
   root=Path(d);(root/'packages/cli/src').mkdir(parents=True)
   (root/'package.json').write_text(json.dumps(dict(workspaces=['packages/*'])))
   (root/'packages/cli/package.json').write_text(json.dumps(dict(name='fixture',version='1')))
   (root/'packages/cli/src/index.ts').write_text('// comment\nexport const value=1;\n')
   (root/'packages/cli/src/native.c').write_text('int value=1;\n')
   def git(*args):subprocess.run(['git','-C',str(root),'-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',*args],capture_output=True,check=True)
   git('init');git('add','.');git('commit','-m','counter scope fixture')
   frozen=inventory(root,'fixture');result=measure(root,frozen,Path(os.environ['HRNS_TS_PARSER']))
   totals=result['totals']['runtime_candidate']
   self.assertFalse(totals['complete']);self.assertIsNone(totals['all_token_lines'])
   self.assertEqual(totals['parsed_subset_token_lines'],1)
   frozen['files'][0]['sha256']='0'*64
   with self.assertRaisesRegex(ValueError,'differs from frozen inventory'):measure(root,frozen,Path(os.environ['HRNS_TS_PARSER']))
if __name__=='__main__':unittest.main()
