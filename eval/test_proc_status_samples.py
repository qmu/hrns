import unittest
from proc_status_samples import summarize,limits_applied

GOOD=b'@@ sample pid=12\nName:\thrns\nState:\tS (sleeping)\nVmHWM:\t8192 kB\nVmRSS:\t4096 kB\nVmSize:\t32000 kB\n@@ end\n'
class Proc(unittest.TestCase):
    def test_known_frames_and_verified_exit_races(self):
        raw=GOOD+GOOD.replace(b'8192',b'9000')+b'@@ sample pid=12\n@@ vanished\n@@ end\n@@ sample pid=12\nState:\tZ (zombie)\n@@ end\n'
        self.assertEqual(summarize(raw),dict(valid=True,samples=2,observed_hwm_kib=9000,observed_rss_kib=4096,observed_vmsize_kib=32000))
    def test_missing_corrupt_unfinished_or_live_errors_are_unknown_not_zero(self):
        variants=[b'',b'@@ sample pid=12\n@@ vanished\n@@ end\n',GOOD.replace(b' kB',b' MB'),GOOD.replace(b'VmRSS:',b'Other:'),
            GOOD.replace(b'8192',b'-1'),GOOD.replace(b'@@ end\n',b''),GOOD+GOOD.replace(b'pid=12',b'pid=13'),
            GOOD.replace(b'@@ end',b'@@ error live_read_failure\n@@ end'),GOOD.replace(b'VmRSS:\t4096 kB',b'VmRSS:\t4096 kB\nVmRSS:\t4096 kB'),b'\xff']
        for raw in variants:
            with self.subTest(raw=raw):
                result=summarize(raw);self.assertFalse(result['valid']);self.assertIsNone(result['observed_hwm_kib'])
    def test_actual_kernel_limits_must_match_both_soft_and_hard(self):
        raw=b'Limit                     Soft Limit           Hard Limit           Units\nMax cpu time              10                   10                   seconds\nMax address space         67108864             67108864             bytes\n'
        self.assertTrue(limits_applied(raw,65536,10))
        for wrong in [raw.replace(b'67108864',b'unlimited'),raw.replace(b'10 ',b'11 ',1),raw+raw,raw.replace(b'bytes',b'kB')]:
            self.assertFalse(limits_applied(wrong,65536,10))
if __name__=='__main__':unittest.main()
