"""Ensure the Full topology sample includes the detached native queue owner."""
import unittest

from native_full_topology import memory_kib, recorded_owner_pid, summarize


class HostTopologyTests(unittest.TestCase):
    def test_tui_and_detached_parent_trees_are_counted_once(self):
        rows = {
            10: (1, 100, '/repo/hrns --preset full'),
            11: (10, 200, '/repo/hrns --json -p'),
            12: (11, 300, '/repo/hrns control serve --run-dir /tmp/broker'),
            20: (1, 400, '/repo/hrns --daemon /tmp/queue'),
            21: (20, 500, '/usr/local/bin/docker exec'),
            22: (20, 600, '/repo/hrns --task-stdin'),
            30: (1, 700, 'unrelated evaluation server'),
        }
        result = summarize(rows, 10, 20)
        self.assertEqual(result['rss_sum_kib'], 2100)
        self.assertEqual(result['process_count'], 6)
        self.assertEqual(result['roles_kib']['native_queue_parent'], 400)
        self.assertEqual(result['roles_kib']['native_inference_broker'], 300)
        self.assertEqual(result['roles_kib']['docker_client'], 500)

    def test_running_job_preserves_owner_after_recovery_record_is_replaced(self):
        state = {'recovery': {'status': 'ready'}, 'jobs': [
            {'id': 'repair', 'status': 'running', 'owner_pid': 20}]}
        self.assertEqual(recorded_owner_pid(state), 20)

    def test_docker_memory_units_are_converted_to_kib(self):
        self.assertEqual(memory_kib('1MiB '), 1024)
        self.assertEqual(memory_kib('2GiB'), 2*1024*1024)
        self.assertEqual(memory_kib('1024B'), 1)
        with self.assertRaises(ValueError):
            memory_kib('unknown')


if __name__ == '__main__':
    unittest.main()
