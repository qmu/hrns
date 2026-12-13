-- Full: visual workflows. A flow is a JSON graph of states and transitions that the agent
-- follows; the UI draws it, highlights the current state from events, and edits it.
-- A state narrows the tools (offered and executable), may set a granted effort, and may
-- add a transient instruction. Transitions are checked before each request, in order.
-- Flows only narrow authority: tools outside a state are denied, efforts stay inside the
-- parent's ceilings. The definition comes from an operator plugin, never from the workspace.
local h = hrns
local F = { definition = nil }
h.flow = F
local always_tools = { finish = true, plan = true, result_read = true }
local conditions = { after_turns = true, used = true, exec_ok = true, exec_failed = true, decision = true, always = true }
local function array(value, limit, label)
  assert(type(value) == "table" and #value <= limit, label .. " must be a bounded list")
  local count = 0
  for key in pairs(value) do
    assert(math.type(key) == "integer" and key >= 1 and key <= #value, label .. " must be a list")
    count = count + 1
  end
  assert(count == #value, label .. " must be a contiguous list")
end
local function text(value, limit)
  return type(value) == "string" and #value > 0 and #value <= limit
end

function F.validate(def)
  assert(type(def) == "table" and def.version == 1, "flow version 1 required")
  assert(type(def.states) == "table" and type(def.start) == "string" and def.states[def.start], "flow needs states and a start state")
  local count = 0
  for name, s in pairs(def.states) do
    count = count + 1
    assert(type(name) == "string" and name:match("^[%w_%-]+$") and #name <= 40, "invalid state name")
    assert(type(s) == "table", "state must be an object")
    assert(s.tools == nil or type(s.tools) == "table", "state tools must be a list")
    if s.tools then
      array(s.tools, 128, "state tools")
      for _, tool in ipairs(s.tools) do assert(text(tool, 128), "tool name must be text") end
    end
    assert(s.label == nil or (type(s.label) == "string" and #s.label <= 200), "state label must be text up to 200 bytes")
    for _, axis in ipairs({"x", "y"}) do
      assert(s[axis] == nil or (type(s[axis]) == "number" and s[axis] >= -100000 and s[axis] <= 100000), "invalid state coordinate")
    end
    assert(s.note == nil or (type(s.note) == "string" and #s.note <= 2000), "state note must be text up to 2000 bytes")
    assert(s.effort == nil or type(s.effort) == "string", "state effort must be a name")
    assert(s.context_bytes == nil or (math.type(s.context_bytes) == "integer" and s.context_bytes >= 8192),
      "state context_bytes must be an integer >= 8192")
  end
  assert(count <= 32, "at most 32 states")
  assert(type(def.transitions or {}) == "table" and #(def.transitions or {}) <= 64, "at most 64 transitions")
  array(def.transitions or {}, 64, "transitions")
  for i, t in ipairs(def.transitions or {}) do
    assert(type(t) == "table", "transition must be an object")
    assert(def.states[t.from] and def.states[t.to], "transition " .. i .. ": unknown state")
    assert(type(t.when) == "table", "transition " .. i .. ": condition required")
    local kinds = 0
    for k, v in pairs(t.when) do
      assert(conditions[k], "transition " .. i .. ": unknown condition " .. tostring(k)); kinds = kinds + 1
      if k == "after_turns" then
        assert(math.type(v) == "integer" and v >= 0 and v <= 1000000, "after_turns must be a bounded nonnegative integer")
      elseif k == "used" then assert(text(v, 128), "used must name a tool")
      elseif k == "decision" then
        assert(type(v) == "table" and text(v.question, 2000), "decision needs a question")
        assert(v.threshold == nil or (type(v.threshold) == "number" and v.threshold >= 0 and v.threshold <= 1), "decision threshold must be 0..1")
      else assert(type(v) == "boolean", "condition flag must be boolean") end
    end
    assert(t.label == nil or (type(t.label) == "string" and #t.label <= 200), "transition label must be text up to 200 bytes")
    assert(kinds == 1, "transition " .. i .. ": exactly one condition")
  end
  return def
end

function F.load(text)
  F.definition = F.validate(type(text) == "string" and h.decode(text) or text)
  F.revision = h.encode(F.definition)
end

-- Lua-built flows use the same model: whatever a plugin defines here is validated,
-- announced as a `flow_definition` event and therefore always drawable by the UI.
F.define = F.load

local function run_state(state)
  if state.flow and state.flow.definition ~= F.revision then
    h.emit(state, { type = "flow_reset", previous = state.flow.current, current = F.definition.start,
      reason = "workflow definition changed" })
    state.flow = nil
  end
  state.flow = state.flow or { definition = F.revision, current = F.definition.start, turns = 0, used = {}, exec_ok = false, exec_failed = false, history = {} }
  return state.flow
end

local function entered(state, run, to, reason)
  local from = run.current
  run.current, run.turns, run.used, run.exec_ok, run.exec_failed = to, 0, {}, false, false
  table.insert(run.history, { from = from, to = to, reason = reason })
  if #run.history > 64 then table.remove(run.history, 1) end
  h.save(state)
  h.emit(state, { type = "flow_state", from = from, to = to, reason = reason })
end

local function holds(state, run, when)
  if when.always then return true end
  if when.after_turns then return run.turns >= when.after_turns end
  if when.used then return run.used[when.used] == true end
  if when.exec_ok then return run.exec_ok end
  if when.exec_failed then return run.exec_failed end
  if when.decision and h.clef and h.decision.clef_model and (host.budget_status().decision_calls_remaining or 0) > 0 then
    local d = when.decision
    local view = hrns.clef_state and hrns.clef_state.view(state) or { requirement = state.task_prompt }
    local answers = h.clef(view, { go = { type = "noul", instructions = d.question } })
    local p = answers and answers.go and answers.go.noul
    h.emit(state, { type = "decision", recipe = "flow", question = d.question, probability = p })
    return p ~= nil and p >= (d.threshold or 0.5)
  end
  return false
end

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request, state)
  if not F.definition or not state then return end
  local run = run_state(state)
  if not run.announced then
    run.announced = true
    h.emit(state, { type = "flow_definition", flow = F.definition, current = run.current })
  end
  if run.checked_at ~= #state.messages then
    run.checked_at = #state.messages
    for _, t in ipairs(F.definition.transitions or {}) do
      if t.from == run.current and holds(state, run, t.when) then
        entered(state, run, t.to, t.label or next(t.when))
        break
      end
    end
  end
  local s = F.definition.states[run.current]
  if h.resources then
    h.resources.context_override = s.context_bytes and math.min(s.context_bytes, h.config.context_bytes) or nil
  end
  if s.tools and type(request.tools) == "table" then
    local allowed = {}
    for _, name in ipairs(s.tools) do allowed[name] = true end
    local kept = h.array({})
    for _, tool in ipairs(request.tools) do
      local name = tool["function"] and tool["function"].name
      if allowed[name] or always_tools[name] then table.insert(kept, tool) end
    end
    request.tools = kept
  end
  if s.effort and h.resources then
    local c = h.resources.ceilings()
    local granted = false
    for _, e in ipairs(c.efforts or {}) do if e == s.effort then granted = true end end
    if granted and s.effort ~= c.default_effort then
      request.options = request.options or {}
      request.options.reasoning_effort = s.effort
    elseif not granted and run.warned ~= run.current then
      run.warned = run.current
      h.emit(state, { type = "flow_warning", state = run.current, message = "effort " .. s.effort .. " is not granted; using the default" })
    end
  end
  if s.note then
    local copy = {}
    for i, m in ipairs(request.messages) do copy[i] = m end
    local last = copy[#copy]
    if not (last and last.role == "system" and last.content == "[flow " .. run.current .. "] " .. s.note) then
      table.insert(copy, { role = "system", content = "[flow " .. run.current .. "] " .. s.note })
    end
    request.messages = copy
  end
end)

-- Pure permission query for parent-selected schema lookup/routing. No transition or effect.
function F.permits(name,state)
  if not F.definition or not state then return true end
  local current=state.flow and state.flow.definition==F.revision and state.flow.current or F.definition.start
  local s=F.definition.states[current]
  if not s then return false end
  if not s.tools or always_tools[name] then return true end
  for _,allowed in ipairs(s.tools) do if name==allowed then return true end end
  return false
end

h.on("before_tool", function(call)
  local state_ref = F.state_ref
  if not F.definition or not state_ref or not state_ref.flow then return true end
  local s = F.definition.states[state_ref.flow.current]
  if not s.tools or always_tools[call.name] then return true end
  for _, name in ipairs(s.tools) do if name == call.name then return true end end
  return false
end)

h.on("assistant", function(event, state)
  if not F.definition then return end
  F.state_ref = state
  local run = run_state(state)
  run.turns = run.turns + 1
end)

h.on("tool_end", function(event, state)
  if not F.definition then return end
  local run = run_state(state)
  if not event.is_error then run.used[event.name] = true end
  if event.name == "exec" and type(event.result) == "string" then
    local code = event.result:match("^exit_code=(%-?%d+)")
    if code == "0" then run.exec_ok = true elseif code then run.exec_failed = true end
  end
end)
