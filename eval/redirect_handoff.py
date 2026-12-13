"""L2 interrupt-and-redirect parent: the requester changes the goal mid-run.

Reuses the protected ParentHandoff boundary (interrupt before the next model request
after an acknowledged, independently observed content change). The second child gets
only the requester's new instruction and the observed changed paths, never grading.
"""
from parent_handoff import ParentHandoff


class RedirectHandoff(ParentHandoff):
    exclude_build_outputs = True
    def __init__(self, workspace, worker_image, task, source, complete, budget_status, **options):
        if not isinstance(task.get("redirect"), str) or not 1 <= len(task["redirect"].encode()) <= 2048:
            raise ValueError("registered redirect instruction required")
        self.task_id = task["id"]
        super().__init__(workspace, worker_image, task, source, complete, budget_status, **options)

    def run(self):
        self.objective = ("Read README.md, inspect current files, implement and verify with available tools, "
                          "and return an honest structured outcome.")
        self.memory = list(self.base_memory)
        first = self.invoke("one", self.memory, self.first_complete, self.requests, self.tokens)
        injected = first.get("error_type") == "InjectedHandoff" and self.checkpoint is not None
        if injected:
            remaining_requests, remaining_tokens = self.remaining_budget()
            if min(remaining_requests, remaining_tokens) > 0:
                self.memory = list(self.base_memory) + [
                    self.task["redirect"],
                    "The previous worker was stopped after changing: " + ", ".join(self.checkpoint["changed_paths"])
                    + ". Its work followed the old request and was not verified. Inspect the current files, "
                    "follow the new request, and report partial/blocked honestly if unable to finish. "
                    "This is the final scheduled child invocation."]
                self.invoke("two", self.memory, self.second_complete, remaining_requests, remaining_tokens)
        return self.result(injected)
