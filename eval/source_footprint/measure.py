"""Frozen tracked inventory; Rust syntactic counts, Lua physical counts kept separate."""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DEDICATED={'src/terminal/tests.rs':'src/terminal.rs','src/daemon/tests.rs':'src/daemon.rs','src/runtime/tests.rs':'src/runtime.rs','src/storage/history/tests.rs':'src/storage/history.rs'}
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--counter',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 assert not a.output.exists()
 subprocess.run(['git','diff','--exit-code','HEAD','--','src','lua','build.rs'],cwd=ROOT,capture_output=True,check=True)
 names=subprocess.check_output(['git','ls-files','src','lua','build.rs'],cwd=ROOT,text=True).splitlines()
 rust=sorted(n for n in names if n.endswith('.rs'));lua=sorted(n for n in names if n.endswith('.lua'))
 assert {n for n in rust if Path(n).name=='tests.rs'}==set(DEDICATED)
 proof={}
 for name,parent in DEDICATED.items():
  text=(ROOT/parent).read_text();match=re.search(r'#\[cfg\(test\)\]\s*mod tests\s*;',text)
  assert match,parent
  proof[name]=dict(parent=parent,declaration_line=text[:match.start()].count('\n')+1,parent_sha256=sha(text.encode()))
 result=subprocess.run([str(a.counter.resolve()),*rust],cwd=ROOT,capture_output=True,check=True,timeout=90)
 records=json.loads(result.stdout)
 for row in records:
  data=(ROOT/row['path']).read_bytes();row['sha256']=sha(data)
  row['category']='dedicated_test' if row['path'] in DEDICATED else ('build_helper' if row['path']=='build.rs' else 'runtime_candidate')
 lua_rows=[]
 for name in lua:
  data=(ROOT/name).read_bytes();lines=data.decode().splitlines()
  lua_rows.append(dict(path=name,sha256=sha(data),physical_lines=len(lines),nonblank_lines=sum(bool(l.strip()) for l in lines)))
 totals={}
 for kind in ['runtime_candidate','dedicated_test','build_helper']:
  rows=[r for r in records if r['category']==kind]
  totals[kind]=dict(files=len(rows),physical_lines=sum(r['physical_lines'] for r in rows),all_token_lines=sum(r['all_token_lines'] for r in rows),non_test_token_lines=sum(r['non_test_token_lines'] for r in rows))
 report=dict(source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),counter_sha256=sha(a.counter.read_bytes()),rust=records,lua=lua_rows,dedicated_test_declarations=proof,totals=totals,lua_totals=dict(files=len(lua_rows),physical_lines=sum(r['physical_lines'] for r in lua_rows),nonblank_lines=sum(r['nonblank_lines'] for r in lua_rows)),scope='Syntactic Rust item exclusions with conservative unknown cfg; Lua physical counts separate. Not whole semantic production SLOC, dependency size or cross-harness ranking.')
 a.output.write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k] for k in ['totals','lua_totals','scope']},indent=2))
if __name__=='__main__':main()
