-- hrns-plugin: adds
-- Recipe: flow_with_review — a workflow built in Lua; still a drawable flow.
-- Explore cheaply, implement, verify; a decision model (Clef) decides when the work is
-- ready for a careful review state at high effort. Because it goes through
-- hrns.flow.define, the UI draws it from the run's `flow_definition` event like any
-- saved flow. Needs Full; the decision transition is skipped without a Clef allowance.
-- API: hrns.flow.define, decision conditions, h.resources ceilings (efforts).
local h = hrns
assert(h.flow, "flow_with_review needs the Full flow module")
local read = { "read", "list", "search" }
local change = { "read", "list", "search", "write", "edit", "append", "exec" }
h.flow.define {
  version = 1, name = "explore, implement, verify, review", start = "explore",
  states = {
    explore = { label = "Explore", tools = read, effort = "none", x = 40, y = 90,
      note = "Read README.md and every doc and decision record it points to before changing anything." },
    implement = { label = "Implement", tools = change, x = 340, y = 90,
      note = "Make the smallest change that meets every requirement." },
    verify = { label = "Verify", tools = { "read", "list", "search", "exec" }, x = 640, y = 90,
      note = "Run the project's checks; go back to implement if one fails." },
    review = { label = "Review", tools = read, effort = "high", x = 640, y = 260,
      note = "Compare the code with every requirement and decision record once more, then finish." },
  },
  transitions = {
    { from = "explore", to = "implement", when = { after_turns = 2 }, label = "read enough" },
    { from = "implement", to = "verify", when = { used = "write" }, label = "changed files" },
    { from = "implement", to = "verify", when = { used = "edit" }, label = "changed files" },
    { from = "verify", to = "implement", when = { exec_failed = true }, label = "check failed" },
    { from = "verify", to = "review", when = { decision = { question = "Do the checks pass and does the change look complete?", threshold = 0.6 } }, label = "looks done" },
    { from = "review", to = "implement", when = { after_turns = 2 }, label = "found a gap" },
  },
}
