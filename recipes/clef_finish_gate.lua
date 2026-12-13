-- hrns-plugin: adds
-- Recipe: clef_finish_gate — a probability check before "done", from a decision model.
-- Clef answers "is every requirement handled?" as a probability. Below `threshold` the
-- worker is sent back once with a neutral checklist; no-change answers to triage stay
-- valid. Uses the separate decision allowance, never main-model requests.
-- API: h.clef, h.on("before_finish"), host.budget_status (decision_calls_remaining).
local h = hrns
assert(h.clef and hrns.clef_state, "clef_finish_gate needs the Full decide module and recipes/clef_state.lua")
local threshold, asked = 0.5, false
h.on("before_finish", function(state, text)
  if asked or not hrns.clef_state.available() then return nil end
  asked = true
  local answers = h.clef(hrns.clef_state.view(state, { agent_report = h.truncate(text, 3000) }), {
    done = { type = "noul", instructions = "Has the agent handled every requirement and checked it? For a triage "
      .. "request, a justified decision to change nothing counts as handled.",
      criteria = { ["true"] = "every requirement handled and checked", ["false"] = "something missing or unchecked" } },
  })
  local p = answers and answers.done and answers.done.noul
  h.emit(state, { type = "decision", recipe = "clef_finish_gate", probability_done = p })
  if p and p < threshold then
    return "Before finishing, re-read README.md and the docs and decision records it points to, and check each "
      .. "requirement against the current files. If the request is triage and the behaviour is documented, changing "
      .. "nothing is correct: finish. Otherwise fix what is missing, check it, then finish."
  end
end)
