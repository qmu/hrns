-- Installed only by the native goal owner. These are worker scheduling quanta,
-- not fresh authority: the Rust parent settles usage and rechecks original bounds.
local h = hrns
local reason = "This worker quantum is exhausted. The goal is incomplete or unverified. "
  .. "Only the native parent may admit another quantum within the original cumulative limits. "
  .. "Inspect saved state and do not replay uncertain effects."
local function exhausted(budget)
  if not budget or budget.broker_requests_remaining == 0
    or budget.broker_token_threshold_remaining == 0 then return end
  if budget.requests_remaining == 0 or budget.token_threshold_remaining == 0 then return reason end
end
h.on("before_turn", exhausted)
h.on("before_inference", exhausted)
h.on("turn_limit", function(budget)
  if budget and (budget.broker_requests_remaining == 0 or budget.broker_token_threshold_remaining == 0) then return end
  return reason
end)

-- Local native observations, not another broker query or fresh authority. Keep
-- notes in history and refresh only on an iteration/time band change or eviction.
h.on("before_request", function(request, state)
  if (state.depth or 0) ~= 0 then return end
  local budget = host.native_goal_budget()
  local wall = budget.goal_wall_time_remaining_ms
  local band = wall <= 30000 and "at most 30 seconds" or wall <= 60000 and "at most 60 seconds"
    or wall <= 300000 and "at most 5 minutes" or "more than 5 minutes"
  local signature = budget.goal_iteration .. ":" .. budget.goal_iterations_remaining .. ":" .. band
  local previous = state.native_goal_budget_note
  if type(previous) == "table" and previous.signature == signature then
    for _, message in ipairs(state.messages) do
      if message.role == "system" and message.content == previous.content then return end
    end
  end
  local note = string.format("Native parent goal envelope as of this note: iteration %d; %d future iterations remain; "
    .. "total goal time remaining is %s. Worker response/time limits are separate and may stop this slice sooner. "
    .. "These observations do not extend any authority or budget. ",
    budget.goal_iteration, budget.goal_iterations_remaining, band)
  if budget.goal_iterations_remaining == 0 then
    note = note .. "This is the final admitted iteration: there is no later native iteration within the original envelope. "
      .. "Prioritize outstanding required verification and review its results before reporting. "
      .. "Do not skip checks or invent completion; report partial/blocked with remaining work when necessary."
  else
    note = note .. "Allocate useful work and verification across the remaining envelope. "
      .. "A partial return does not guarantee another admission; only the native parent checks the original bounds."
  end
  h.append_history_note(request, state, note)
  state.native_goal_budget_note = {signature=signature, content=note}
  h.save(state)
end)
