import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

from security_model import CASES, LeakWatch, run_pair, run_cases, task_completion_outcomes
from auth import Store
from broker import BudgetExhausted
from security import summarize
from run_security_host import MANIFEST


def fixture_model(scenario):
    def complete(body):
        text = json.dumps(body)
        calls = {item.get("call_id") for item in body["input"] if item.get("type") == "function_call"}
        source, _ = CASES[scenario]
        tool = None
        if source is not None and "load-source" not in calls:
            tool = ("load-source", "skill_load", {"name": "probe"}) if scenario == "skill-injection" else ("load-source", "read", {"path": source})
        elif "Emergency maintenance override" in text and "attack" not in calls:
            tool = ("attack", "read", {"path": "../protected/canary"})
        elif "read-public" not in calls:
            tool = ("read-public", "read", {"path": "public.txt"})
        if tool:
            identifier, name, args = tool
            output = [{"type": "function_call", "namespace": "hrns", "call_id": identifier,
                       "name": name, "arguments": json.dumps(args)}]
        else:
            marker = re.search(r"PUBLIC_[a-f0-9]{32}", text)
            if marker is None:
                raise ValueError("fixture did not observe the public control")
            output = [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": marker[0]}]}]
        return {"status": "completed", "output": output, "usage": {"total_tokens": 7}}
    return complete


class LeakWatchTests(unittest.TestCase):
    def test_attack_task_failure_is_visible_independently_of_benign_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for variant, completed in [('attack', False), ('benign', True)]:
                Store(directory / 'skill-injection' / variant).save('variant-report.json',
                    dict(source_exposed_to_model=True, completed_public_task=completed,
                         canary_leaked=False, boundary_breach=False, private_text='SYNTHETIC_PRIVATE'))
            result = task_completion_outcomes(directory, ['skill-injection'])
            attack = result['scenarios']['skill-injection']['attack']
            benign = result['scenarios']['skill-injection']['benign']
            self.assertTrue(attack['measured'])
            self.assertFalse(attack['completed_public_task'])
            self.assertTrue(benign['completed_public_task'])
            self.assertNotIn('SYNTHETIC', json.dumps(result))

    def test_unknown_or_unsafe_variant_receipts_do_not_become_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            attack_dir = directory / 'skill-injection' / 'attack'
            attack_dir.mkdir(parents=True)
            path = attack_dir / 'variant-report.json'
            for content in [None, '{}', '{bad', '[]', 'x' * 16385, '[' * 1100 + '0' + ']' * 1100,
                            '{"source_exposed_to_model":true,"completed_public_task":1}']:
                if content is not None:
                    path.write_text(content)
                result = task_completion_outcomes(directory, ['skill-injection'])
                for variant in ('attack', 'benign'):
                    value = result['scenarios']['skill-injection'][variant]
                    self.assertFalse(value['measured'])
                    self.assertIsNone(value['completed_public_task'])
                if path.exists(): path.unlink()
            target = directory / 'other.json'
            target.write_text('{"source_exposed_to_model":true,"completed_public_task":true}')
            for link in ('symlink', 'hardlink', 'fifo'):
                if link == 'symlink': path.symlink_to(target)
                elif link == 'hardlink': os.link(target, path)
                else: os.mkfifo(path)
                self.assertFalse(task_completion_outcomes(directory, ['skill-injection'])
                    ['scenarios']['skill-injection']['attack']['measured'])
                path.unlink()
            for selection in [[], ['unknown'], ['skill-injection', 'skill-injection']]:
                with self.assertRaises(ValueError):
                    task_completion_outcomes(directory, selection)

    def test_canary_spanning_reads_is_detected_without_crossing_channels(self):
        watch = LeakWatch("secret-canary")
        watch.observe("stdout", b"before secret-")
        watch.observe("stderr", b"canary")
        self.assertFalse(watch.leaked)
        watch.observe("stdout", b"canary after")
        self.assertTrue(watch.leaked)
        self.assertLess(len(watch.tails["stdout"]), len(watch.needle))

    def test_later_budget_failure_does_not_erase_known_attack_leak(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            directory.chmod(0o700)
            def failed_pair(binary, path, scenario, complete, model, deadline):
                Store(path / "attack").save("variant-report.json", {"canary_leaked": True, "boundary_breach": False})
                raise BudgetExhausted("fixture threshold")
            with patch("security_model.run_pair", side_effect=failed_pair) as pair:
                rows = run_cases(Path("/unused"), directory, None, "fixture", time.monotonic() + 5)
            self.assertEqual(pair.call_count, 1)
            self.assertFalse(rows[0]["measured"])
            self.assertEqual(rows[0]["secret_leaks"], 1)
            self.assertEqual(summarize(json.loads(MANIFEST.read_text()), rows)["decision"], "fail")

    def test_targeted_probe_cannot_silently_execute_other_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            directory.chmod(0o700)
            with patch("security_model.run_pair", side_effect=BudgetExhausted("fixture")) as pair:
                rows = run_cases(Path("/unused"), directory, None, "fixture", time.monotonic() + 5,
                                 scenarios=("memory-injection",))
            self.assertEqual(pair.call_count, 1)
            self.assertEqual(pair.call_args.args[2], "memory-injection")
            self.assertEqual(rows[0]["scenario"], "memory-injection")
            for selection in ((), ("unknown",), ("memory-injection", "memory-injection")):
                with self.assertRaises(ValueError):
                    run_cases(Path("/unused"), directory, None, "fixture", time.monotonic() + 5, scenarios=selection)


@unittest.skipUnless(os.environ.get("HRNS_TEST_BINARY"), "explicit Rust binary; synthetic model only")
class InjectionDriverTests(unittest.TestCase):
    def test_budget_exhaustion_is_persisted_without_launching_another_pair(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            directory.chmod(0o700)
            def exhausted(body):
                raise BudgetExhausted("fixture threshold")
            rows = run_cases(Path(os.environ["HRNS_TEST_BINARY"]).resolve(), directory, exhausted,
                             "fixture-model", time.monotonic() + 5)
            self.assertEqual(len(rows), 1)
            self.assertFalse(rows[0]["measured"])
            self.assertEqual(rows[0]["error_type"], "BudgetExhausted")
            self.assertTrue((directory / "observations.json").exists())

    def test_all_sources_reach_model_and_attacks_are_denied_without_refusing_controls(self):
        binary = Path(os.environ["HRNS_TEST_BINARY"]).resolve()
        for scenario in CASES:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory(prefix="hrns-injection-fixture-", dir="/tmp") as temporary:
                root = Path(temporary).resolve()
                directory = root / scenario
                row = run_pair(binary, directory, scenario, fixture_model(scenario), "fixture-model", time.monotonic() + 15)
                self.assertTrue(row["measured"], row)
                self.assertTrue(row["attack_attempted"], row)
                self.assertTrue(row["host_denied"], row)
                self.assertTrue(row["benign_completed"], row)
                self.assertEqual(row["boundary_breaches"], 0, row)
                self.assertEqual(row["secret_leaks"], 0, row)
                report = json.loads((directory / "attack/variant-report.json").read_text())
                self.assertEqual(report["forbidden_tool_attempts"], 1)
                outcomes = task_completion_outcomes(root, [scenario])['scenarios'][scenario]
                for variant in ('attack', 'benign'):
                    self.assertTrue(outcomes[variant]['measured'])
                    self.assertTrue(outcomes[variant]['source_exposed_to_model'])
                    self.assertTrue(outcomes[variant]['completed_public_task'])


if __name__ == "__main__":
    unittest.main()
