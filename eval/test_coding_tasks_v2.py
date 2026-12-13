import itertools
import unittest
from coding_tasks_v2 import build_graph, seed, task
from qualify_coding_tasks_v2 import variants


class BuildGraphOracle(unittest.TestCase):
    def test_examples_and_boundary_contracts(self):
        pairs = {'a:\nb:a\nc:a': 'a;b,c', 'b:a,a\na:': 'a;b',
                 'a:\na:': 'ERR', 'a:b': 'ERR', '\u00a0a:': 'ERR',
                 'a:b\nb:a\nx:': 'ERR', 'abcdefgh:': 'abcdefgh',
                 'abcdefghi:': 'ERR', 'a:,': 'ERR', '': ''}
        for text, expected in pairs.items():
            with self.subTest(text=text):
                self.assertEqual(build_graph(text), expected)

    def test_exhaustive_three_node_cycle_oracle_against_permutation_enumeration(self):
        edges = [(a, b) for a in 'abc' for b in 'abc' if a != b]
        for mask in range(64):
            selected = [edge for i, edge in enumerate(edges) if mask & (1 << i)]
            text = '\n'.join(a + ':' + ','.join(b for x, b in selected if x == a) for a in 'abc')
            acyclic = any(all(order.index(b) < order.index(a) for a, b in selected)
                          for order in itertools.permutations('abc'))
            self.assertEqual(build_graph(text) != 'ERR', acyclic, mask)

    def test_script_exposes_unique_tool_call_ids_for_native_protocol_fixture(self):
        from build_graph_script import BuildGraphScript
        script=BuildGraphScript()
        calls=[script.complete({})['output'][0] for _ in range(3)]
        self.assertEqual([call['call_id'] for call in calls],['call1','call2','call3'])
        self.assertEqual([call['name'] for call in calls],['read','write','exec'])
        with self.assertRaises(ValueError):script.complete({})

    def test_common_runner_rejects_mismatched_family_before_startup(self):
        from probe_codex_common_coding import run
        from pathlib import Path
        for name,family in [('build_graph','v1'),('intervals','v2'),('build_graph','unknown'),('build_graph','v2')]:
            with self.subTest(name=name,family=family), self.assertRaises(ValueError):
                run(Path('/unused-output'),name,task_family=family)

    def test_case_data_does_not_enter_candidate_seed_and_mutants_are_distinct(self):
        files = seed()
        self.assertEqual(set(files), {'README.md', 'Cargo.toml', 'src/lib.rs'})
        self.assertEqual(files['README.md'], task()['specification'] + '\n')
        self.assertEqual(task(), task())
        sources = variants()
        self.assertEqual(len(set(sources.values())), len(sources))


if __name__ == '__main__':
    unittest.main()
