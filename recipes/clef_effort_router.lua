-- hrns-plugin: adds
-- Recipe: clef_effort_router — a decision model sets the main model's effort per step.
-- Before each request after the first, Clef scores how hard the next step is from the
-- requirement and the last few messages. Easy steps run at the cheapest granted effort,
-- hard ones at the strongest; the middle keeps the default. Low-confidence answers keep
-- the default. Uses the decision allowance only.
-- API: h.clef (score question), h.resources.once, h.resources.ceilings.
local h = hrns
assert(h.clef and h.resources and hrns.clef_state, "clef_effort_router needs Full and recipes/clef_state.lua")
local rank = { none = 0, minimal = 1, low = 2, medium = 3, high = 4, xhigh = 5, max = 6 }
local efforts = h.resources.ceilings().efforts or {}
local cheapest, strongest
for _, e in ipairs(efforts) do
  if not cheapest or (rank[e] or 9) < (rank[cheapest] or 9) then cheapest = e end
  if not strongest or (rank[e] or 0) > (rank[strongest] or 0) then strongest = e end
end
local last_seen = 0
local function replied(state)
  for _, message in ipairs(state.messages) do if message.role == "assistant" then return true end end
  return false
end
table.insert(h.hooks.before_request, function(request, state)
  if not state or not replied(state) or #state.messages == last_seen or not hrns.clef_state.available() then return end
  last_seen = #state.messages
  local answers = h.clef(hrns.clef_state.view(state), {
    difficulty = { type = "score", instructions = "How much careful reasoning does the agent's next step need?",
      criteria = { "routine: read, list, or a mechanical edit", "moderate", "hard: subtle logic, failing tests, interacting rules" } },
  })
  local a = answers and answers.difficulty
  if type(a) ~= "table" or (a.confidence or 0) < 0.2 then return end
  local choice
  if a.score < 0.6 and cheapest then choice = cheapest elseif a.score > 1.3 and strongest then choice = strongest end
  if choice and choice ~= h.resources.ceilings().default_effort then
    h.resources.once({ reasoning_effort = choice })
    request.options = request.options or {}
    request.options.reasoning_effort = choice
  end
  h.emit(state, { type = "decision", recipe = "clef_effort_router", score = a.score, confidence = a.confidence, effort = choice })
end)
