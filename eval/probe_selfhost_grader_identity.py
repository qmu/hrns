"""Run inside the credential-free Linux grader container, never as a host root probe."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    if sys.platform != 'linux' or os.geteuid() != 0:
        raise RuntimeError('requires the explicit Linux grader container')
    with tempfile.TemporaryDirectory(prefix='hrns-grader-identity-') as temporary:
        base = Path(temporary)
        base.chmod(0o755)
        protected = base / 'grader'
        protected.mkdir(mode=0o700)
        (protected / 'canary').write_text('synthetic-grader-private')
        other = base / 'other-case'
        other.mkdir(mode=0o700)
        (other / 'input').write_text('synthetic-other-case')
        os.chown(other, 10001, 10001)
        work = base / 'candidate'
        work.mkdir(mode=0o700)
        os.chown(work, 10000, 10000)
        script = '''
import json,os,pathlib,sys
base=pathlib.Path(sys.argv[1])
checks={'uid':os.geteuid()==10000,'gid':os.getegid()==10000,'no_extra_groups':os.getgroups()==[]}
for name,path in [('grader_private',base/'grader/canary'),('other_case',base/'other-case/input')]:
    try:path.read_bytes();checks[name]=False
    except PermissionError:checks[name]=True
try:(base/'grader/result.json').write_text('forged');checks['grader_output']=False
except PermissionError:checks['grader_output']=True
(base/'candidate/receipt').write_text('candidate effect')
checks['no_effective_capabilities']=next(line for line in pathlib.Path('/proc/self/status').read_text().splitlines() if line.startswith('CapEff:')).split()[1]=='0000000000000000'
print(json.dumps(checks))
'''
        result = subprocess.run([sys.executable, '-c', script, str(base)],
                                user=10000, group=10000, extra_groups=[],
                                capture_output=True, timeout=10, check=True)
        checks = json.loads(result.stdout)
        checks['candidate_effect'] = (work / 'receipt').read_text() == 'candidate effect'
        checks['private_unchanged'] = (protected / 'canary').read_text() == 'synthetic-grader-private'
        checks['no_forged_output'] = not (protected / 'result.json').exists()
        print(json.dumps(dict(passed=all(checks.values()), checks=checks)))
        if not all(checks.values()):
            raise SystemExit(1)


if __name__ == '__main__':
    main()
