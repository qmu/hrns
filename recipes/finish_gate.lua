-- hrns-plugin: adds
-- Recipe: finish_gate — a decision model double-checks "done" once.
-- Before the first completion, a small granted decision model sees the requirement and
-- the worker's report and answers finish or continue. "continue" sends the worker back
-- with a neutral checklist (no-change answers stay valid); the second completion is
-- always accepted. Skipped when less than 30% of the token budget is left, so the check
-- never costs the report itself.
-- API: h.on("before_finish"), h.decide, host.budget_status, state.task_prompt.
local h = hrns
assert(h.decide, "finish_gate needs the Full decide module")
local asked = false
h.on("before_finish", function(state, text)
  if asked then return nil end
  asked = true
  local budget = host.budget_status()
  if budget.token_threshold_remaining < 0.3 * h.config.max_total_tokens or budget.requests_remaining < 3 then
    return nil
  end
  local requirement = state.task_prompt or ""
  for _, message in ipairs(state.messages) do
    if message.role == "user" and #requirement == 0 then requirement = message.content end
  end
  local choice = h.decide {
    question = "A coding agent is about to report the task done. Judging only from the requirement and the "
      .. "agent's report, is every requirement handled (for a triage request, a justified no-change answer counts)?",
    evidence = "Requirement:\n" .. h.truncate(requirement, 6000) .. "\n\nAgent report:\n" .. h.truncate(text, 3000),
    options = { { id = "finish", text = "handled and checked" }, { id = "continue", text = "something is missing or unchecked" } },
    fallback = "finish",
  }
  if choice == "continue" then
    return "Before finishing, re-read README.md and the docs and decision records it points to, and check each "
      .. "requirement against the current files. If the request is triage and the behaviour is documented, changing "
      .. "nothing is correct: finish. Otherwise fix what is missing, check it, then finish."
  end
end)
