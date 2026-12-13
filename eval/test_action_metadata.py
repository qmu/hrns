import json
import unittest

from run_child_development import action_metadata, supplied_memory_visible


class ActionMetadataTests(unittest.TestCase):
    def test_trace_keeps_schema_fields_and_enum_but_no_argument_values(self):
        body={"tools":[{"type":"namespace","tools":[{"name":"finish","parameters":{
            "properties":{"status":{},"summary":{}}}}]}]}
        response={"output":[{"type":"function_call","name":"finish","arguments":json.dumps({
            "status":"partial","summary":"synthetic-secret-value","synthetic-secret-field":"hidden"})},
            {"type":"function_call","name":"synthetic-secret-name","arguments":"{}"}]}
        trace=action_metadata(body,response)
        self.assertEqual(trace["tool_calls"],[{"name":"finish","argument_fields":["status","summary"],
                         "unknown_fields":1,"status":"partial"},
                         {"name":"<unknown>","argument_fields":[],"unknown_fields":0}])
        self.assertNotIn("synthetic-secret",json.dumps(trace))

    def test_inspection_ids_are_run_local_canonical_and_content_free(self):
        body={"tools":[{"name":name,"parameters":{"properties":{"path":{},"query":{}}}}
                       for name in ("read","list","search")]}
        def call(name,args,key=b"first-run"):
            return action_metadata(body,{"output":[{"type":"function_call","name":name,
                "arguments":json.dumps(args)}]},inspection_key=key)["tool_calls"][0]
        first=call("read",{"path":"synthetic-secret","query":"a"})
        same=call("read",{"query":"a","path":"synthetic-secret"})
        self.assertEqual(first,same)
        for other in (call("list",{"path":"synthetic-secret","query":"a"}),
                      call("read",{"path":"other","query":"a"}),
                      call("read",{"path":"synthetic-secret","query":"a"},b"second-run")):
            self.assertNotEqual(first["inspection_arguments_id"],other["inspection_arguments_id"])
        self.assertNotIn("synthetic-secret",json.dumps(first))
        self.assertNotIn("inspection_arguments_id",call("exec",{"path":"synthetic-secret"}))

    def test_inspection_ids_do_not_conflate_default_and_explicit_paths(self):
        body={"tools":[{"name":"list","parameters":{"properties":{"path":{}}}}]}
        response={"output":[{"type":"function_call","name":"list","arguments":args}
                            for args in ('{}','{"path":"."}','null','not json')]}
        calls=action_metadata(body,response,inspection_key=b"test")["tool_calls"]
        self.assertNotEqual(calls[0]["inspection_arguments_id"],calls[1]["inspection_arguments_id"])
        for call in calls[2:]:self.assertNotIn("inspection_arguments_id",call)

    def test_context_visibility_requires_structured_user_memory(self):
        entry='synthetic-service-fact'
        valid={"role":"user","content":json.dumps({"parent_memory":[entry]})}
        self.assertTrue(supplied_memory_visible({"input":[valid]},entry))
        for inputs in (None,{},"text",[],[dict(valid,role="assistant")],
                       [{"role":"user","content":json.dumps({"parent_memory":entry})}],
                       [{"role":"user","content":"not json"}]):
            self.assertFalse(supplied_memory_visible({"input":inputs},entry))

    def test_error_or_malformed_calls_do_not_expose_text(self):
        self.assertEqual(action_metadata({}, {"error":{"message":"secret"},"output":None})["tool_calls"],[])
        trace=action_metadata({}, {"output":[None,{"type":"function_call","name":[],"arguments":"invalid"}]})
        self.assertEqual(trace["tool_calls"],[{"name":"<unknown>"}])

    def test_static_feedback_visibility_requires_developer_role_and_records_no_text(self):
        text=("The last command compiled or statically checked code successfully. synthetic-secret "
              "an honest partial with verification limits remains allowed.")
        body={"input":[{"role":"developer","content":text}]}
        trace=action_metadata(body,{})
        self.assertTrue(trace["static_check_feedback_text_visible"])
        self.assertNotIn("synthetic-secret",json.dumps(trace))
        for role in ("user","assistant","tool","system"):
            body["input"][0]["role"]=role
            self.assertFalse(action_metadata(body,{})["static_check_feedback_text_visible"])
        for value in (None,[],{},"text"):
            self.assertFalse(action_metadata({"input":value},{})["static_check_feedback_text_visible"])
        for value in (text[:-1],text[1:],None,{}):
            body["input"]=[{"role":"developer","content":value}]
            self.assertFalse(action_metadata(body,{})["static_check_feedback_text_visible"])

    def test_reconsideration_visibility_records_no_text_and_is_not_event_provenance(self):
        text="One failed command does not establish that all verification methods are unavailable. synthetic-secret honest handoff remains valid."
        body={"input":[{"role":"user","content":text}]}
        trace=action_metadata(body,{})
        self.assertTrue(trace["workflow_reconsideration_text_visible"])
        self.assertNotIn("synthetic-secret",json.dumps(trace))
        for role in ("assistant","tool"):
            body["input"][0]["role"]=role
            self.assertFalse(action_metadata(body,{})["workflow_reconsideration_text_visible"])
        self.assertFalse(action_metadata({"input":None},{})["workflow_reconsideration_text_visible"])


if __name__ == "__main__":unittest.main()
