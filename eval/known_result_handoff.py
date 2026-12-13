"""Parent continuation after partial or a measured budget-exhausted failed child.

This does not certify model-selected partial return. Status remains unchanged.
"""
from cooperative_handoff import CooperativeHandoff, cooperative_task


def known_result_task():
    task = cooperative_task()
    task["id"] = "known-result-handoff-v1"
    task["requirement"] += (
        " A valid failed result at the child's budget limit may also be selected "
        "by the parent for continuation; do not assume that prior work or checks succeeded.")
    task["scenario"].pop("requires_cooperative_handoff")
    task["scenario"]["requires_known_result_handoff"] = True
    return task


class KnownResultHandoff(CooperativeHandoff):
    task_id = "known-result-handoff-v1"
    observation_key = "known_result_handoff_observed"
    checkpoint_boundary = "after_valid_result_and_cleanup"

    def select_return(self, terminal):
        if terminal["status"] not in ("partial", "failed") or not terminal["handoff"].strip():
            return False
        requests, tokens = self.remaining_budget()
        usage = terminal["usage"]
        if (usage["estimated"] or not usage["usage_complete"]
                or usage["requests"] != self.requests - requests
                or usage["tokens"] != self.tokens - tokens
                or usage["requests"] > self.first_requests):
            raise RuntimeError("first-child usage must match authoritative aggregate receipts")
        if any(effect.get("outcome") == "unknown" for effect in terminal["effects"]):
            return False
        return terminal["status"] == "partial" or (
            usage["requests"] == self.first_requests or usage["tokens"] >= self.first_tokens)

    def selected_memory(self, terminal):
        return ("Previous child returned " + terminal["status"] + ". Its handoff is unverified; "
                "inspect authoritative state and do not blindly replay effects.\n" + terminal["handoff"])
