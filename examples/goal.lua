-- hrns-plugin: adds
-- Optional Standard/Full session goal policy. No timers, inference, or authority
-- grants: a parent still owns admission, wake-up, deadlines and acceptance.
local h = hrns
assert(h.policy.iteration_yield and not host.task_mode, "goal policy requires a normal Standard/Full session")
local pending = {}
-- An explicit bounded wait must reach the parent instead of the generic partial nudge.
h.goal_waiting = function(state)
  local selected = pending[state.id]
  return selected ~= nil and selected.status == "waiting"
end
local function root(state) return (state.depth or 0) == 0 end
local function nearing_deadline(budget)
  local wall = budget and budget.wall_time_remaining_ms
  if math.type(wall) == "integer" and wall >= 0 and wall <= 30000 then
    return "Iteration yielded before starting more work because the parent reports at most 30 seconds remaining. "
      .. "The goal is incomplete or unverified. Inspect saved state before continuing; do not replay uncertain effects. "
      .. "Only the parent may admit another iteration within the existing total budget and deadline."
  end
end
h.on("before_turn", nearing_deadline)
h.on("before_tool_call", function(budget, _, call)
  local tool = call and call["function"] and h.tools[call["function"].name]
  -- A bounded bookkeeping finish may close a response that arrived near the
  -- deadline. Once any call is deferred, core closes the rest without dispatch.
  if tool and tool.finish_bookkeeping then return end
  return nearing_deadline(budget)
end)
local function goal(state)
  local value = state.goal_v1
  assert(type(value) == "table" and value.version == 1 and value.goal_id == state.id,
    "missing or incompatible session goal")
  assert(math.type(value.revision) == "integer" and value.revision >= 0
    and value.revision < 1000000000, "goal revision exhausted or invalid")
  assert(type(value.objective) == "string" and #value.objective > 0 and #value.objective <= 65536,
    "goal objective must be 1-65536 bytes")
  return value
end

h.on("run_start", function(_, state)
  if not root(state) then return end
  pending[state.id] = nil
  if state.goal_v1 == nil then
    local objective
    for _, message in ipairs(state.messages) do
      if message.role == "user" and type(message.content) == "string" then
        objective = message.content; break
      end
    end
    assert(objective and #objective > 0 and #objective <= 65536,
      "goal policy requires an initial user goal of at most 65536 bytes")
    state.goal_v1 = {version=1, goal_id=state.id, objective=objective, revision=0, status="active"}
  end
  goal(state)
  h.save(state)
end)

h.tool {
  name = "goal",
  finish_bookkeeping = true,
  description = "Read the original goal and last committed checkpoint. This invocation is already running, even after a waiting checkpoint; do not select active merely to resume. Selection chooses the next partial outcome, not the checkpoint status. Before waiting, finish the work possible with inputs already available. A future dependency does not justify skipping earlier work. Describe only observed work, not intended or assumed results. For an external wait, use next_status=waiting, reason, wait_seconds=1-86400 and finish=true to save a partial waiting outcome and end this invocation in one call. Must be the last call after observing workspace results. Without finish, selection is pending until plan.finish partial; the previous persisted status is not the selection. This grants no wake-up or budget. Use plan.finish for completed/blocked outcomes; completion remains a claim.",
  parameters = h.object({
    next_status = {type="string", enum=h.array({"active","waiting"})},
    reason = {type="string", maxLength=4096},
    wait_seconds = {type="integer"},
    finish = {type="boolean"},
  }),
  run = function(a, ctx)
    assert(root(ctx.state), "only the root may select goal continuation")
    local value = goal(ctx.state)
    assert(not a.finish or a.next_status == "waiting", "finish requires next_status=waiting")
    if a.next_status then
      assert(a.next_status == "active" or a.next_status == "waiting", "invalid goal continuation")
      assert(a.reason == nil or (type(a.reason) == "string" and #a.reason <= 4096), "bounded goal reason required")
      if a.next_status == "waiting" then
        assert(a.reason and a.reason:find("%S"), "waiting needs a reason")
        assert(math.type(a.wait_seconds) == "integer" and a.wait_seconds >= 1 and a.wait_seconds <= 86400,
          "wait_seconds must be 1-86400")
      else assert(a.wait_seconds == nil, "wait_seconds applies only to waiting") end
      if a.finish then
        assert(ctx.finish, "completion is unavailable outside the agent loop")
        -- Validate the core's batch/result ordering before changing the selection.
        ctx.finish(h.truncate(a.reason, math.min(4096, h.config.context_bytes / 2)))
        ctx.state.finish_status = "partial"
        ctx.state.chose_partial = true
        ctx.state.finish_explicit = true
      end
      pending[ctx.state.id] = {status=a.next_status, reason=a.reason, wait_seconds=a.wait_seconds}
    else
      assert(a.reason == nil and a.wait_seconds == nil, "continuation fields require next_status")
    end
    local selected = pending[ctx.state.id]
    return {current_invocation={status="running", next_partial_status=selected and selected.status or "active",
      finish_requested=a.finish == true},
      goal=value, selected=selected,
      next_action=a.finish and "Partial waiting finish requested; the checkpoint is published only after normal finish gates and persistence."
        or selected and selected.status == "waiting"
        and "Waiting is selected but not committed. End partial with goal next_status=waiting, reason, wait_seconds, finish=true, or plan.finish finish_status=partial. Do not poll for the absent dependency."
        or "This invocation is running. The goal field is the last committed checkpoint; selecting active does not rewrite it. Perform the remaining work and observe its results, then use plan.finish for the outcome."}
  end,
}

h.on("finish_commit", function(outcome, state)
  if not root(state) then return end
  local previous = goal(state)
  local selected = pending[state.id] or {status="active"}
  local status = outcome.status == "partial" and selected.status or "active"
  if outcome.status == "completed" then status = "completed"
  elseif outcome.status == "blocked" or outcome.status == "failed" or outcome.status == "cancelled"
    or outcome.source == "budget" or outcome.source == "context" then status = "blocked" end
  -- Do not mutate the previous record until the replacement is fully prepared.
  local value = {version=1, goal_id=previous.goal_id, objective=previous.objective,
    revision=previous.revision+1, status=status, outcome_status=outcome.status,
    outcome_source=outcome.source, reason=outcome.summary}
  if status == "waiting" then
    value.reason, value.wait_seconds = selected.reason, selected.wait_seconds
  elseif status == "active" and selected.reason then value.reason = selected.reason end
  state.goal_v1 = value
end)

h.on("before_request", function(request, state)
  if not root(state) then return end
  local value = goal(state)
  assert(value.wait_seconds == nil or (math.type(value.wait_seconds) == "integer"
    and value.wait_seconds >= 1 and value.wait_seconds <= 86400), "invalid goal wait_seconds")
  local messages = h.array({})
  for _, message in ipairs(request.messages) do messages[#messages+1] = message end
  messages[#messages+1] = {role="system", content="Persistent session goal (candidate state, not grading): "
    .. h.encode({goal_id=h.truncate(value.goal_id, 128), revision=value.revision,
      checkpoint_status=h.truncate(value.status, 16),
      invocation_status="running", next_partial_status=pending[state.id] and pending[state.id].status or "active",
      outcome_status=value.outcome_status and h.truncate(value.outcome_status, 32),
      outcome_source=value.outcome_source and h.truncate(value.outcome_source, 64),
      reason=value.reason and h.truncate(value.reason, 256), wait_seconds=value.wait_seconds})
    .. "\nObjective preview (read goal for the complete objective): " .. h.truncate(value.objective, 512)
    .. (value.revision == 0 and "\nThis is the initial invocation: no previous goal checkpoint records completed work." or "")
    .. "\ncheckpoint_status is the last committed outcome, not this invocation. You are already running; do not spend calls trying to change that checkpoint to active. Work on the remaining requirements and verify results. Process available input before waiting for later input; do not claim reads, writes or checks without observed tool results. Read goal for full state when needed. "
    .. "Use plan.finish for completed/partial/blocked results. For an external wait, goal next_status=waiting with finish=true ends partial in one call; "
    .. "do not create busy loops or claim waiting time as progress. Parent admission and limits remain in force."}
  assert(#messages[#messages].content <= 4096, "goal status note exceeds display budget")
  request.messages = messages
end)
