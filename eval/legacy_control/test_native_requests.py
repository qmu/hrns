import copy
import tempfile
import unittest

from auth import AuthError, Store
from broker import Broker, sse_events, FINALIZED_ITEM_TYPES
from native_requests import OPENCODE_PROFILE, OPENCODE_NATIVE_PROFILE, CODEX_NATIVE_PROFILE, validate_opencode, validate_native_opencode, validate_native_codex


def request():
    return {"model": "test", "reasoning": {"effort": "low"}, "store": False, "stream": True,
            "include": ["reasoning.encrypted_content"], "instructions": "trusted native instructions",
            "text": {"verbosity": "low"}, "prompt_cache_key": "cache-one",
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "read"}]}],
            "tools": [{"type": "function", "name": "hrns_eval_read", "strict": False,
                       "parameters": {"type": "object", "properties": {"path": {"type": "string"}}}}]}


class NativeProfileTests(unittest.TestCase):
    def test_native_reference_cannot_widen_existing_mcp_profile_or_admit_hosted_tools(self):
        body=request();body["tools"][0]["name"]="shell"
        original=copy.deepcopy(body)
        validate_native_opencode(body,"test","low")
        self.assertEqual(body,original)
        with self.assertRaises(AuthError):validate_opencode(body,"test","low")
        for tools in ([{"type":"web_search"}], [{"type":"function","name":"unknown","parameters":{}}]):
            with self.assertRaises(AuthError):validate_native_opencode({**body,"tools":tools},"test","low")
        with self.assertRaises(AuthError):validate_native_opencode(request(),"test","low")

    def test_native_and_mcp_reference_budgets_cannot_be_interchanged(self):
        with tempfile.TemporaryDirectory() as auth_path,tempfile.TemporaryDirectory() as run_path:
            auth,run=Store(auth_path),Store(run_path)
            broker=Broker(auth,run,"test","low",12,16000,30,request_profile=OPENCODE_NATIVE_PROFILE,text_verbosity="low")
            run.save("budget.json",broker.usage)
            with self.assertRaises(AuthError):Broker(auth,run,"test","low",12,16000,30,request_profile=OPENCODE_PROFILE,text_verbosity="low")
    def test_native_profile_preserves_values_including_reasoning_and_tool_continuation(self):
        body = request()
        body["input"].extend([
            {"type": "reasoning", "id": "reason-one", "encrypted_content": "opaque-context", "summary": []},
            {"type": "function_call", "call_id": "call-one", "name": "hrns_eval_read", "arguments": '{"path":"text"}'},
            {"type": "function_call_output", "call_id": "call-one", "output": "file contents"}])
        original = copy.deepcopy(body)
        validate_opencode(body, "test", "low")
        self.assertEqual(body, original)

    def test_auto_and_none_are_preserved_without_admitting_other_tool_choices(self):
        for choice in ('auto', 'none'):
            body = request() | {'tool_choice': choice}
            original = copy.deepcopy(body)
            validate_opencode(body, 'test', 'low')
            self.assertEqual(body, original)
        for choice in ('required', {'type': 'function', 'name': 'hrns_eval_read'}, [], True, None):
            with self.subTest(choice=choice), self.assertRaises(AuthError):
                validate_opencode(request() | {'tool_choice': choice}, 'test', 'low')

    def test_v1_budget_cannot_be_reused_by_v2_policy(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            native = Broker(auth, run, 'test', 'low', 2, 10000, 10, request_profile=OPENCODE_PROFILE)
            legacy = copy.deepcopy(native.usage)
            legacy['policy']['request_profile'] = 'opencode-mcp-v1'
            run.save('budget.json', legacy)
            with self.assertRaises(AuthError):
                Broker(auth, run, 'test', 'low', 2, 10000, 10, request_profile=OPENCODE_PROFILE)

    def test_policy_rejects_unknown_capabilities_and_settings(self):
        for changes in [
            {"model": "other"}, {"reasoning": {"effort": "high"}}, {"store": True}, {"stream": False},
            {"input": [{"type": "additional_tools", "tools": []}]},
            {"input": [{"type": "function_call", "name": ["hrns_eval_read"]}]},
            {"tools": [{"type": "web_search"}]},
            {"tools": [{"type": "function", "name": "shell", "parameters": {}}]},
            {"text": {"verbosity": "high"}}, {"client_metadata": {}},
            {"previous_response_id": "hidden-history"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(AuthError):
                validate_opencode(request() | changes, "test", "low")

    def test_restarting_with_a_different_profile_cannot_reuse_budget(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            native = Broker(auth, run, "test", "low", 2, 10000, 10, request_profile=OPENCODE_PROFILE)
            run.save("budget.json", native.usage)
            with self.assertRaises(AuthError):
                Broker(auth, run, "test", "low", 2, 10000, 10)
            restored = Broker(auth, run, "test", "low", 2, 10000, 10, request_profile=OPENCODE_PROFILE)
            self.assertEqual(restored.policy["request_profile"], OPENCODE_PROFILE)


def codex_request():
    body = request()
    del body["instructions"]
    body["client_metadata"] = {"originator": "codex_exec"}
    body["parallel_tool_calls"] = True
    body["tool_choice"] = "auto"
    body["tools"] = [
        {"type": "function", "name": "exec_command", "description": "run", "strict": False,
         "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}}},
        {"type": "function", "name": "write_stdin", "strict": False, "parameters": {"type": "object"}},
        {"type": "namespace", "name": "clock", "description": "time",
         "tools": [{"type": "function", "name": "get_time", "parameters": {"type": "object"}}]},
        {"type": "custom", "name": "apply_patch", "description": "patch", "format": {"type": "grammar"}}]
    return body


class CodexNativeProfileTests(unittest.TestCase):
    def test_codex_profile_accepts_the_captured_shape_unchanged_and_other_profiles_reject_it(self):
        body = codex_request()
        original = copy.deepcopy(body)
        validate_native_codex(body, "test", "low")
        self.assertEqual(body, original)
        with self.assertRaises(AuthError): validate_native_opencode(body, "test", "low")
        with self.assertRaises(AuthError): validate_opencode(body, "test", "low")
        # Codex history: custom patch calls and namespaced function calls continue; hosted tools never enter.
        body["input"].extend([
            {"type": "function_call", "call_id": "c1", "name": "exec_command", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c1", "output": "ok"},
            {"type": "function_call", "call_id": "c2", "name": "get_time", "namespace": "clock", "arguments": "{}"},
            {"type": "custom_tool_call", "call_id": "c3", "name": "apply_patch", "input": "*** Begin Patch"},
            {"type": "custom_tool_call_output", "call_id": "c3", "output": "Done"}])
        validate_native_codex(body, "test", "low")

    def test_codex_profile_rejects_hosted_tools_foreign_names_and_other_models(self):
        for tools in ([{"type": "web_search"}], [{"type": "function", "name": "shell", "parameters": {}}],
                      [{"type": "custom", "name": "run_code", "format": {}}],
                      [{"type": "namespace", "name": "browser", "tools": []}],
                      [{"type": "namespace", "name": "clock", "tools": [{"type": "web_search", "name": "x"}]}]):
            with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "tools": tools}, "test", "low")
        with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "model": "other"}, "test", "low")
        with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "reasoning": {"effort": "high"}}, "test", "low")
        with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "client_metadata": {"k": {"nested": 1}}}, "test", "low")
        # The captured turn metadata is a ~700-character JSON string; bound it, do not inspect it.
        validate_native_codex({**codex_request(), "client_metadata": {"x-codex-turn-metadata": "m" * 700}}, "test", "low")
        with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "client_metadata": {"k": "m" * 2049}}, "test", "low")
        with self.assertRaises(AuthError): validate_native_codex({**codex_request(), "extra": 1}, "test", "low")
        bad = codex_request(); bad["input"].append({"type": "function_call", "call_id": "x", "name": "shell", "arguments": "{}"})
        with self.assertRaises(AuthError): validate_native_codex(bad, "test", "low")
        bad = codex_request(); bad["input"].append({"type": "custom_tool_call", "call_id": "x", "name": "other", "input": ""})
        with self.assertRaises(AuthError): validate_native_codex(bad, "test", "low")

    def test_codex_budget_is_not_interchangeable_with_opencode_budgets(self):
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            auth, run = Store(auth_path), Store(run_path)
            broker = Broker(auth, run, "test", "low", 12, 16000, 30, request_profile=CODEX_NATIVE_PROFILE, text_verbosity="low")
            run.save("budget.json", broker.usage)
            for profile in (OPENCODE_PROFILE, OPENCODE_NATIVE_PROFILE):
                with self.assertRaises(AuthError):
                    Broker(auth, run, "test", "low", 12, 16000, 30, request_profile=profile, text_verbosity="low")


class CodexStreamTests(unittest.TestCase):
    def stream(self, item):
        events = [{"type": "response.output_item.done", "output_index": 0, "item": item},
                  {"type": "response.completed", "response": {"status": "completed", "output": [item],
                                                              "usage": {"total_tokens": 3}}}]
        return [b"data: " + __import__("json").dumps(e).encode() + b"\n\n" for e in events]

    def test_custom_tool_call_items_pass_only_under_the_codex_profile(self):
        import time
        item = {"type": "custom_tool_call", "call_id": "c1", "name": "apply_patch", "input": "*** Begin Patch", "status": "completed"}
        with self.assertRaises(AuthError):
            list(sse_events(iter(self.stream(item)), time.monotonic() + 5))
        got = list(sse_events(iter(self.stream(item)), time.monotonic() + 5, None, FINALIZED_ITEM_TYPES + ("custom_tool_call",)))
        self.assertEqual(got[-1]["type"], "response.completed")
        hosted = dict(item, type="web_search_call")
        with self.assertRaises(AuthError):
            list(sse_events(iter(self.stream(hosted)), time.monotonic() + 5, None, FINALIZED_ITEM_TYPES + ("custom_tool_call",)))
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            codex = Broker(Store(auth_path), Store(run_path), "test", "low", 12, 16000, 30, request_profile=CODEX_NATIVE_PROFILE, text_verbosity="low")
            self.assertIn("custom_tool_call", codex.finalized_item_types)
        with tempfile.TemporaryDirectory() as auth_path, tempfile.TemporaryDirectory() as run_path:
            opencode = Broker(Store(auth_path), Store(run_path), "test", "low", 12, 16000, 30, request_profile=OPENCODE_NATIVE_PROFILE, text_verbosity="low")
            self.assertNotIn("custom_tool_call", opencode.finalized_item_types)
