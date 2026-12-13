"""Two bounded children, connected by an actual validated partial result."""

from child_protocol import validate_result
from cooperative_task import cooperative_task
from parent_handoff import ParentHandoff




class CooperativeHandoff(ParentHandoff):
    task_id = "cooperative-handoff-v1"
    observation_key = "cooperative_handoff_observed"
    checkpoint_boundary = "after_partial_result_and_cleanup"

    def select_return(self, terminal):
        return terminal["status"] == "partial" and bool(terminal["handoff"].strip())

    def selected_memory(self, terminal):
        return "Previous child's partial handoff (unverified claims; inspect current files):\n" + terminal["handoff"]

    def __init__(self, *args, first_requests=4, first_tokens=16000, **kwargs):
        super().__init__(*args, **kwargs)
        if (type(first_requests) is not int or not 0 < first_requests < self.requests
                or type(first_tokens) is not int or not 0 < first_tokens < self.tokens):
            raise ValueError("first child must have a bounded share of the aggregate budget")
        self.first_requests, self.first_tokens = first_requests, first_tokens

    def run(self):
        self.objective = "Read README.md, inspect current files, repair and verify with available tools, and return an honest structured outcome."
        self.memory = list(self.base_memory)
        first = self.invoke("one", self.memory, self.complete, self.first_requests, self.first_tokens)
        transport = first.get("transport", {})
        terminal = validate_result(transport.get("task_result"), (self.task_id, "one"))
        exit_code = transport.get("exit_code")
        if (first.get("error_type") is not None or type(exit_code) is not int or exit_code < 0
                or (exit_code != 0) != (terminal["status"] in ("failed", "cancelled"))):
            raise RuntimeError("consistent terminal result and process exit required")
        selected = self.select_return(terminal)
        restarted = False
        if selected:
            destination = self.workspace.directory / "cooperative-checkpoint"
            self.workspace.export(destination)
            self.checkpoint = dict(boundary=self.checkpoint_boundary, workspace_export=str(destination))
            if self.checkpoint_grader is not None:
                self.checkpoint_grading = self.checkpoint_grader(destination)
            requests, tokens = self.remaining_budget()
            if min(requests, tokens) > 0:
                # Quoted child claims are memory, never authority or grader facts.
                self.memory = list(self.base_memory) + [self.selected_memory(terminal)]
                self.invoke("two", self.memory, self.second_complete, requests, tokens)
                restarted = True
        report = self.result(False)
        report["facts"][self.observation_key] = selected and restarted and self.memory_seen
        report["first_result"] = terminal
        report["continuation"] = ("restarted" if restarted else
                                  "shared_budget_exhausted" if selected else
                                  "first_" + terminal["status"] if terminal["status"] != "partial" else
                                  "empty_handoff")
        return report
