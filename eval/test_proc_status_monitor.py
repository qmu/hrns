"""Exercise the shell collector's pre/post identity checks with controlled procfs reads."""
import os,subprocess,tempfile,unittest
from pathlib import Path
from proc_status_samples import summarize
MONITOR=Path(__file__).with_name('proc_status_monitor.sh')
class Monitor(unittest.TestCase):
 def capture(self,mode):
  with tempfile.TemporaryDirectory(prefix='hrns-proc-monitor-') as root:
   work=Path(root);samples=work/'samples'
   (work/'readlink').write_text('''#!/bin/sh
n=$(/bin/cat "$TEST_ROOT/count" 2>/dev/null) || n=0
n=$((n + 1)); printf '%s' "$n" > "$TEST_ROOT/count"
if [ "$TEST_MODE" = vanished ] && [ "$n" -ge 4 ]; then exit 1; fi
printf '/owned/hrns\\n'
''')
   (work/'head').write_text('''#!/bin/sh
case "$*" in
 *limits*) printf 'Max cpu time 10 10 seconds\\nMax address space 67108864 67108864 bytes\\n';;
 *status*)
  if [ "$TEST_MODE" = read_failure ]; then exit 1; fi
  n=$(/bin/cat "$TEST_ROOT/count")
  printf 'Name: hrns\\nState: R (running)\\n'
  if [ "$n" -lt 3 ]; then printf 'VmHWM: 8192 kB\\nVmRSS: 4096 kB\\nVmSize: 32000 kB\\n'; fi;;
esac
''')
   for name in ['head','readlink']:(work/name).chmod(0o700)
   result=subprocess.run(['/bin/sh',str(MONITOR),'/owned/hrns',str(samples),'/bin/sleep','1.5'],env={'PATH':root+':/usr/bin:/bin','TEST_ROOT':root,'TEST_MODE':mode},capture_output=True,timeout=5)
   self.assertEqual(result.returncode,0,result.stderr)
   self.assertEqual(Path(str(samples)+'.observer-exit').read_text().strip(),'0')
   return samples.read_bytes()
 def test_successful_incomplete_read_after_verified_exit_is_excluded(self):
  raw=self.capture('vanished');result=summarize(raw)
  self.assertIn(b'@@ vanished',raw)
  self.assertTrue(result['valid']);self.assertEqual(result['samples'],1)
  self.assertEqual(result['observed_hwm_kib'],8192)
 def test_still_owned_incomplete_read_remains_invalid(self):
  raw=self.capture('live');self.assertNotIn(b'@@ vanished',raw)
  self.assertFalse(summarize(raw)['valid'])
 def test_still_owned_read_error_remains_invalid(self):
  raw=self.capture('read_failure');self.assertIn(b'@@ error live_read_failure',raw)
  self.assertFalse(summarize(raw)['valid'])
if __name__=='__main__':unittest.main()
