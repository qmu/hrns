import subprocess,tarfile,tempfile,unittest
from pathlib import Path
from eval.build_native_linux_task_backend import source_paths


class LinuxSourceScope(unittest.TestCase):
    def test_product_archive_keeps_code_and_compile_assets_without_history_corpus(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            subprocess.run(['git','init',temp],capture_output=True,check=True)
            names=['Cargo.toml','Cargo.lock','src/main.rs','lua/core.lua','ui/index.html',
                'tests/fixtures/native-identity/synthetic-private.der','eval/fixtures/native_mcp_delivery_call.sse',
                'eval/evidence/custom-input/data.json','eval/evidence/unrelated/large.json']
            for name in names:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('committed data\n')
            source='const DATA: &str = include_str!("../eval/evidence/custom-input/data.json");\n'
            (root/'src/main.rs').write_text(source)
            for args in [('add','.'),('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture')]:
                subprocess.run(['git','-C',temp,*args],capture_output=True,check=True)
            commit=subprocess.check_output(['git','-C',temp,'rev-parse','HEAD']).decode().strip()
            (root/'src/main.rs').write_text('dirty worktree must not enter archive')
            paths=source_paths(commit,'product',root)
            self.assertNotIn('eval',paths);self.assertNotIn('eval/evidence',paths)
            archive=root/'source.tar'
            with archive.open('wb') as stream:
                subprocess.run(['git','-C',temp,'archive',commit,'--',*paths],stdout=stream,check=True)
            with tarfile.open(archive) as tar:
                self.assertEqual(tar.extractfile('src/main.rs').read(),source.encode())
                files={m.name for m in tar if m.isfile()}
                self.assertEqual(files,set(names)-{'eval/evidence/unrelated/large.json'})
            self.assertEqual(source_paths(commit,'repository',root),[])
            original=subprocess.check_output(['git','-C',temp,'archive',commit])
            unchanged=subprocess.check_output(['git','-C',temp,'archive',commit,'--'])
            self.assertEqual(original,unchanged)
            with self.assertRaises(ValueError):source_paths(commit,'unknown',root)

    def test_product_scope_refuses_missing_core_inputs(self):
        from unittest.mock import patch
        with patch('eval.build_native_linux_task_backend.subprocess.check_output',return_value='src/main.rs\n'):
            with self.assertRaisesRegex(ValueError,'incomplete'):source_paths('fixture','product')


if __name__=='__main__':unittest.main()
