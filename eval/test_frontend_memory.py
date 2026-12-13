import json
import tempfile
import unittest
from pathlib import Path

from frontend_memory import NativeFrontend, codex_events, parse_sample
from run_frontend_memory_compare import hrns_plan, summarize, validate


class FakeDocker:
    program, environment = "docker", {}


class FakeWorkspace:
    docker, owner, uid, gid, name = FakeDocker(), "owner-1", 1000, 1000, "vol-1"


def plan(root):
    files = {}
    for name in ("opencode", "codex", "codex_rg", "codex_catalog", "native_controller"):
        path = root / name
        path.write_bytes(name.encode())
        files[name] = str(path)
    import hashlib
    from hard_tasks import TASKS, fingerprint
    task = next(t for t in TASKS if t["id"] == "spec-registry-12")
    sha = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in
           (("opencode", "opencode"), ("codex", "codex"), ("codex_rg", "codex_rg"),
            ("codex_catalog", "codex_catalog"), ("native_controller", "native_controller"))}
    return dict(kind="frontend_memory_compare_v1", model="gpt-6-luna", reasoning_effort="low", verbosity="low",
                attempts_per_cell=1, docker="/usr/local/bin/docker", helper_image="sha256:" + "a" * 64,
                worker_image="sha256:" + "b" * 64, worker_sha256="c" * 64, rust_image="sha256:" + "d" * 64,
                task_sha256={"spec-registry-12": fingerprint(task)}, source_sha256={},
                cells=[dict(frontend="hrns", task="spec-registry-12", max_requests=12, token_threshold=48000, wall_seconds=180,
                            worker_limits=dict(context_bytes=49152, tool_output_bytes=4096, max_tool_calls=12, resource_level=0)),
                       dict(frontend="codex", task="spec-registry-12", max_requests=12, token_threshold=48000, wall_seconds=600,
                            candidate_memory_mib=1024, candidate_pids=128)],
                **files, **{k + "_sha256": v for k, v in sha.items()})


class FrontendMemoryTests(unittest.TestCase):
    def test_raw_candidate_streams_survive_event_parsing_and_tail_truncation(self):
        from unittest.mock import Mock, patch
        import io
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            native=NativeFrontend(plan(root),dict(frontend='codex'),FakeWorkspace(),root,100)
            native.candidate_args=lambda token: ({},['create'])
            metadata={'Id':'fixture-container','Config':{'Labels':{'io.hrns.executor.owner':'owner-1'}}}
            docker=Mock();docker.program='unused-docker';docker.environment={}
            docker.run.side_effect=[b'',json.dumps([metadata]).encode(),json.dumps([{'State':{'ExitCode':0,'OOMKilled':False}}]).encode()]
            native.docker=docker
            native.observer=Mock();native.observer.finish.return_value={}
            process=Mock();process.stdout=io.BytesIO();process.stderr=io.BytesIO();process.poll.return_value=0
            stdout=b'not-json\xff\n';stderr=b'x'*4096+b'\xfe'
            with patch('frontend_memory.subprocess.Popen',return_value=process),patch('frontend_memory.drain',return_value=({'stdout':stdout,'stderr':stderr},False,False)):
                result=native.run('SYNTHETIC_CAPABILITY_NOT_FOR_RECORDING')
            self.assertEqual((root/'candidate.stdout').read_bytes(),stdout)
            self.assertEqual((root/'candidate.stderr').read_bytes(),stderr)
            self.assertEqual(len(result['candidate_stderr_tail']),2000)
            self.assertEqual(result['events']['invalid_lines'],1)

    def test_samples_parse_strictly_and_codex_events_extract_completion(self):
        self.assertEqual(parse_sample("1200 3400 3\n"), (1200, 3400, 3))
        self.assertIsNone(parse_sample("x 1 2"))
        self.assertIsNone(parse_sample("1 2"))
        lines = [json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": "node x", "status": "completed"}}),
                 "not json", json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "done"}}),
                 json.dumps({"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 1}})]
        parsed = codex_events("\n".join(lines).encode())
        self.assertEqual((parsed["event_count"], parsed["invalid_lines"], parsed["final_text"], parsed["turn_completed"]),
                         (3, 1, "done", True))
        self.assertEqual(parsed["tool_calls"][0]["tool"], "command_execution")
        failed = codex_events(json.dumps({"type": "turn.failed", "error": {"message": "budget"}}).encode())
        self.assertEqual((failed["turn_completed"], failed["turn_failed"]), (False, "budget"))

    def test_candidate_arguments_bound_the_same_way_for_both_native_frontends(self):
        with tempfile.TemporaryDirectory() as root:
            p = plan(Path(root))
            for frontend in ("opencode", "codex"):
                cell = dict(p["cells"][1], frontend=frontend)
                native = NativeFrontend(p, cell, FakeWorkspace(), Path(root), 0)
                config, args = native.candidate_args("tok")
                self.assertIn("--memory=1024m", args)
                self.assertIn("--pids-limit=128", args)
                self.assertIn("--read-only", args)
                self.assertNotIn("--privileged", args)
                self.assertIn(f"--network", args)
                joined = " ".join(args)
                self.assertIn("tok", joined)
                self.assertIn("volume-nocopy", joined)
                if frontend == "codex":
                    self.assertIn("danger-full-access", args)
                    self.assertIn("--ask-for-approval", args)
                    self.assertIn("--disable", args)
                    self.assertTrue(any(a.startswith("model_providers.hrns_gateway.base_url=") for a in args))
                else:
                    self.assertEqual(config["agents"]["build"]["steps"], 12)

    def test_explicit_effort_reaches_both_clients_without_changing_frozen_plan(self):
        with tempfile.TemporaryDirectory() as root:
            p = plan(Path(root))
            p["reasoning_effort"] = "high"
            p["codex_reasoning_summary"] = "none"
            for frontend in ("codex", "opencode"):
                native = NativeFrontend(p, dict(p["cells"][1], frontend=frontend),
                                        FakeWorkspace(), Path(root), 0)
                config, args = native.candidate_args("synthetic-token")
                if frontend == "codex":
                    self.assertIn('model_reasoning_effort="high"', args)
                    self.assertIn('model_reasoning_summary="none"', args)
                else:
                    self.assertIn("openai/gpt-6-luna#hrns_high", args)
                    self.assertEqual(config["providers"]["openai"]["models"][p["model"]]["variants"],
                                     [{"id": "hrns_high", "settings": {"reasoningEffort": "high"}}])
            # The existing registered comparison remains low-only.
            with self.assertRaises(ValueError):
                validate(p)
            p["reasoning_effort"] = "unsupported"
            for frontend in ("codex", "opencode"):
                native = NativeFrontend(p, dict(p["cells"][1], frontend=frontend),
                                        FakeWorkspace(), Path(root), 0)
                with self.assertRaises(ValueError):
                    native.candidate_args("synthetic-token")

    def test_opencode_model_limits_are_explicit_and_checked_before_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);p=plan(root)
            p['opencode_model_limits']=dict(context=200000,output=4096)
            native=NativeFrontend(p,dict(p['cells'][1],frontend='opencode',max_requests=4),FakeWorkspace(),root,0)
            config,args=native.candidate_args('synthetic-only')
            self.assertEqual(config['providers']['openai']['models'][p['model']]['limit'],p['opencode_model_limits'])
            for bad in [dict(context=True,output=4096),dict(context=200000),dict(context=4096,output=8192)]:
                native.plan=dict(p,opencode_model_limits=bad)
                with self.assertRaises(ValueError):native.candidate_args('synthetic-only')

    def test_plan_validation_and_hrns_envelope_are_frozen(self):
        with tempfile.TemporaryDirectory() as root:
            p = plan(Path(root))
            tasks = validate(p)
            self.assertIn("spec-registry-12", tasks)
            sub = hrns_plan(p, p["cells"][0])
            self.assertEqual((sub["max_requests_per_task"], sub["token_threshold_per_task"], sub["memory_observer"]),
                             (12, 48000, True))
            self.assertEqual(sub["worker_limits"]["context_bytes"], 49152)
            for bad in (dict(p, model="other"), dict(p, cells=[]),
                        dict(p, cells=[dict(p["cells"][0], token_threshold=64000)]),
                        dict(p, cells=[dict(p["cells"][1], frontend="claude")]),
                        dict(p, cells=[dict(p["cells"][1], candidate_memory_mib=64)]),
                        dict(p, codex_sha256="0" * 64)):
                with self.assertRaises((ValueError, KeyError)):
                    validate(bad)
            summary = summarize(p["cells"][1], dict(passed=False, budget=dict(requests=3, tokens=100),
                                                    memory=dict(main_vmhwm_kib=5, tree_rss_peak_kib=7)))
            self.assertEqual((summary["requests"], summary["tree_rss_peak_kib"]), (3, 7))


if __name__ == "__main__":
    unittest.main()
