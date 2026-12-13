import unittest
import hashlib,json,subprocess,tempfile
from pathlib import Path
from .monorepo import closure,category,inventory

class DeclaredSourceScope(unittest.TestCase):
 def test_committed_git_bytes_and_package_scope_without_following_links(self):
  cache=Path.home()/'Library/Caches/agent-worktrees/hrns/source-footprint/fixtures';cache.mkdir(parents=True,exist_ok=True)
  with tempfile.TemporaryDirectory(dir=cache) as tmp:
   base=Path(tmp);repo=base/'repo';repo.mkdir();(base/'foreign').write_text('UNREAD_FOREIGN_PAYLOAD')
   def write(path,value):
    p=repo/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
   write('package.json',json.dumps({'workspaces':['packages/*']}))
   for name in ['cli','core','dev']:
    write(f'packages/{name}/package.json',json.dumps({'name':name,'version':'fixture','dependencies':{'core':'workspace:*'} if name=='cli' else {},'devDependencies':{'dev':'workspace:*'} if name=='cli' else {}}))
    write(f'packages/{name}/src/main.ts','throw new Error("never execute counted source");\n')
   write('packages/cli/src/main.test.ts','fixture test\n')
   (repo/'packages/cli/src/link.ts').symlink_to(base/'foreign')
   def git(*args):subprocess.run(['git','-C',str(repo),'-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',*args],capture_output=True,check=True)
   git('init');git('add','.');git('commit','-m','source inventory fixture')
   write('packages/cli/src/main.ts','uncommitted bytes must not be counted\n')
   result=inventory(repo,'cli');rows={r['path']:r for r in result['files']}
   self.assertEqual(set(result['packages']),{'cli','core'})
   self.assertEqual(rows['packages/cli/src/main.ts']['sha256'],hashlib.sha256(b'throw new Error("never execute counted source");\n').hexdigest())
   self.assertEqual(rows['packages/cli/src/link.ts']['category'],'special_entry_not_followed')
   self.assertEqual(rows['packages/cli/src/main.test.ts']['category'],'test_or_fixture')
   self.assertNotIn('UNREAD_FOREIGN_PAYLOAD',json.dumps(result))
   git('add','.');git('commit','-m','later source')
   head=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
   old=inventory(repo,'cli',result['commit'])
   self.assertEqual(old['files'],result['files'])
   self.assertNotEqual(inventory(repo,'cli')['files'],old['files'])
   self.assertEqual(subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),head)
   with self.assertRaisesRegex(ValueError,'full source commit'):inventory(repo,'cli','--all')

 def test_transitive_optional_peer_and_dev_separation_with_cycle(self):
  packages={'cli':{'dependencies':{'core':'workspace:*','external':'1'},'devDependencies':{'tests':'workspace:*'}},'core':{'optionalDependencies':{'tool':'workspace:*'},'peerDependencies':{'peer':'2'}},'tool':{'dependencies':{'cli':'workspace:*'}},'tests':{}}
  selected,external=closure(packages,'cli')
  self.assertEqual(selected,{'cli','core','tool'});self.assertEqual(external,{'cli':{'external':'1'},'core':{'peer':'2'}})
  with self.assertRaisesRegex(ValueError,'missing workspace dependency'):closure({'cli':{'dependencies':{'absent':'workspace:*'}}},'cli')

 def test_uncertain_source_is_not_silently_dropped_or_scored(self):
  expected={'src/core.ts':'runtime_candidate','bin/run.cjs':'runtime_candidate','src/core.test.ts':'test_or_fixture','src/fixtures/input.ts':'test_or_fixture','src/vendor/parser.js':'vendor_or_generated_convention','src/model.gen.ts':'vendor_or_generated_convention','src/types.d.ts':'declaration','script/build.ts':'other_code_review_required'}
  for path,label in expected.items():
   with self.subTest(path=path):self.assertEqual(category(path),label)
