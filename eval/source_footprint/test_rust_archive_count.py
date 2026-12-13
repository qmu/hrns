import hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
from .rust_archive_count import measure


@unittest.skipUnless(os.environ.get('HRNS_RUST_COUNTER'),'explicit immutable syntax counter required')
class RustArchiveCount(unittest.TestCase):
    def test_parse_failure_is_retained_unknowns_are_bounded_and_code_is_not_executed(self):
        with tempfile.TemporaryDirectory() as temp:
            repo=Path(temp)/'repo';repo.mkdir();cache=Path(temp)/'cache'
            sources={'main.rs':'fn main() { std::process::exit(99); }\n','invalid.rs':'fn {\n','unknown.lua':'-- comment\nos.exit(99)\n'}
            subprocess.run(['git','init',str(repo)],capture_output=True,check=True)
            for n,text in sources.items():(repo/n).write_text(text)
            for args in [('add','.'),('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture')]:
                subprocess.run(['git','-C',str(repo),*args],capture_output=True,check=True)
            commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD']).decode().strip()
            inventory=dict(commit=commit,files=[dict(path=n,category='runtime_candidate',sha256=hashlib.sha256(t.encode()).hexdigest(),nonblank_lines=len(t.splitlines())) for n,t in sources.items()])
            counter=Path(os.environ['HRNS_RUST_COUNTER'])
            result=measure(repo,inventory,counter,cache);rows={r['path']:r for r in result['files']}
            self.assertEqual(rows['main.rs']['all_token_lines'],1)
            self.assertEqual(rows['invalid.rs']['status'],'parse_failure')
            self.assertEqual(rows['unknown.lua']['status'],'unsupported_language')
            self.assertEqual(result['totals']['all_token_line_lower_bound'],1)
            self.assertEqual(result['totals']['all_token_line_upper_bound'],4)
            self.assertEqual(len(result['failures']),2) # original batch and isolated bad input
            self.assertFalse(list(cache.iterdir()))
            inventory['files'][0]['sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'hash differs'):measure(repo,inventory,counter,cache)
            self.assertFalse(list(cache.iterdir()))
