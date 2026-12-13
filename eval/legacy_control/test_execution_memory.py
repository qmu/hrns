import json
import unittest

from executor import docker_execution_memory, ExecutorError


class ExecutionMemoryTests(unittest.TestCase):
    def test_unknown_workspace_execution_is_not_advertised(self):
        data=docker_execution_memory()
        facts=json.loads(data)
        self.assertNotIn('workspace_mount_allows_exec',facts)
        self.assertNotIn('executable_output_directory',facts)
        self.assertNotIn('compiled_probe_guidance',facts)
        self.assertLessEqual(len(data.encode()),1024)
        self.assertTrue(facts['temporary_mount_noexec'])
        self.assertFalse(facts['temporary_state_persists'])
        self.assertTrue(facts['fresh_container_per_command'])

    def test_only_explicit_boolean_workspace_facts_can_be_advertised(self):
        for allowed in (True,False):
            facts=json.loads(docker_execution_memory(workspace_executable=allowed))
            self.assertIs(facts['workspace_mount_allows_exec'],allowed)
            self.assertEqual('executable_output_directory' in facts,allowed)
            self.assertEqual('compiled_probe_guidance' in facts,allowed)
            if allowed:
                self.assertEqual(facts['executable_output_directory'],'/workspace')
                self.assertLessEqual(len(docker_execution_memory(workspace_executable=allowed).encode()),1024)
        for bad in (1,'yes',{},[]):
            with self.assertRaises(ExecutorError):docker_execution_memory(workspace_executable=bad)
