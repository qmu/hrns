import json,subprocess,tempfile,unittest
from pathlib import Path
from .rust_inventory import inventory,relative


class RustInventory(unittest.TestCase):
    def test_committed_runtime_closure_not_worktree_or_dev_or_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            def git(*args):return subprocess.check_output(['git','-C',temp,*args],stderr=subprocess.DEVNULL).decode().strip()
            def put(name,text):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
            git('init');git('config','user.email','fixture@example.invalid');git('config','user.name','fixture')
            put('ws/Cargo.toml','[workspace]\nmembers=["cli","library","platform","dev","build"]\n[workspace.dependencies]\ninternal={path="library"}\n')
            put('ws/cli/Cargo.toml','[package]\nname="cli"\nversion="1.0.0"\n[dependencies]\ninternal={workspace=true,optional=true}\nserde="1"\n[target.\'cfg(windows)\'.dependencies]\nplatform={path="../platform"}\n[dev-dependencies]\ndev={path="../dev"}\n[build-dependencies]\nbuild={path="../build"}\n')
            for name in ['library','platform','dev','build']:
                put('ws/'+name+'/Cargo.toml',f'[package]\nname="{name}"\nversion="1.0.0"\n')
                put('ws/'+name+'/src/lib.rs','pub fn included() {}\n')
            put('ws/cli/src/main.rs','fn main() {}\n');put('ws/cli/src/tests.rs','#[test] fn test() {}\n')
            put('recipes/example.lua','return "data only"\n')
            put('--output=leak.rs','pub fn data_only() {}\n')
            git('add','.');git('commit','-qm','fixture');commit=git('rev-parse','HEAD')
            put('ws/cli/src/main.rs','uncommitted content must not count')
            result=inventory(root,'ws/cli','ws',commit)
            self.assertEqual(set(result['packages']),{'ws/cli','ws/library','ws/platform'})
            rows={r['path']:r for r in result['files']}
            self.assertEqual(rows['ws/cli/src/tests.rs']['category'],'test_or_fixture')
            self.assertEqual(rows['ws/cli/src/main.rs']['bytes'],len('fn main() {}\n'))
            self.assertEqual(result['external_declared_dependencies']['ws/cli'],{'serde':'1'})
            self.assertEqual(git('rev-parse','HEAD'),commit)
            with_extras=inventory(root,'ws/cli','ws',commit,{'recipes':'optional_recipe'})
            self.assertEqual(next(r for r in with_extras['files'] if r['path']=='recipes/example.lua')['category'],'optional_recipe')
            dash=inventory(root,'ws/cli','ws',commit,{'--output=leak.rs':'optional_recipe'})
            self.assertIn('--output=leak.rs',{r['path'] for r in dash['files']})
            self.assertFalse((root/'leak.rs').exists())

    def test_custom_source_path_without_src_and_escape_refusal(self):
        for base,path in [('', '../outside'),('ws/cli','../../../outside'),('', '/absolute'),('', 'a\\b')]:
            with self.assertRaises(ValueError):relative(base,path)
        self.assertEqual(relative('ws/cli','../library'),'ws/library')
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            subprocess.run(['git','init',temp],capture_output=True,check=True)
            (root/'Cargo.toml').write_text('[workspace]\n[package]\nname="custom"\nversion="1.0.0"\n[lib]\npath="entry.rs"\n')
            (root/'entry.rs').write_text('pub fn entry() {}\n')
            for args in [('add','.'),('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture')]:
                subprocess.run(['git','-C',temp,*args],capture_output=True,check=True)
            commit=subprocess.check_output(['git','-C',temp,'rev-parse','HEAD']).decode().strip()
            result=inventory(root,'.','.',commit)
            self.assertEqual([x['path'] for x in result['files']],['entry.rs'])
            self.assertEqual(result['files'][0]['category'],'runtime_candidate')
