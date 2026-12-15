local h = hrns

local function request_band(remaining)
  local band = 0
  while remaining > 1 do remaining = remaining // 2; band = band + 1 end
  return band
end
local function token_band(remaining)
  if h.config.max_total_tokens <= 0 then return 0 end
  return math.min(4, remaining * 4 // h.config.max_total_tokens)
end
local function note_in_history(state)
  for i = #state.messages, 1, -1 do
    if state.messages[i].role == "system" and state.messages[i].content == state.budget_note then return true end
  end
  return false
end

function h.with_budget(request, state)
  if h.policy and h.policy.guidance == false then return end
  if h.inspection_feedback then h.inspection_feedback(request, state) end
  if h.work_progress_feedback then h.work_progress_feedback(request, state) end
  local budget = host.budget_status()
  local offered = type(request.tools) == "table" and #request.tools or 0
  if h.return_tools then h.return_tools(request, state, budget) end
  local withheld = offered > 0 and (type(request.tools) ~= "table" or #request.tools < offered)
  local planning, plan_finish_offered = "", false
  local definitions = type(request.tools) == "table" and request.tools or {}
  for _, tool in ipairs(definitions) do
    local definition = tool["function"]
    if definition and definition.name == "plan" then
      planning = "Avoid plan-only responses when independent inspection can accompany planning. "
      if definition.parameters and definition.parameters.properties and definition.parameters.properties.finish then
        plan_finish_offered = true
        planning = planning .. "After observing checks, use plan.finish to submit the final report with the final plan update. "
      end
      break
    end
  end
  local closing = ""
  -- Small budgets: spread-out reads and edits are the usual way they run out.
  if budget.requests_remaining >= 3 and budget.requests_remaining <= 16 then
    closing = "Small budget: request every independent read in one response and every known edit in one response; "
      .. "do not re-list paths already shown. "
  end
  if h.policy.coding_budget_guidance and not host.task_mode and (state.depth or 0) == 0
    and type(budget.wall_time_remaining_ms) == "number"
    and budget.wall_time_remaining_ms <= 30000 then
    closing = closing .. "Parent-reported wall time is at most 30 seconds as of this note; the hard deadline still applies. "
      .. "Use observed results to close or hand off unfinished work truthfully. "
      .. "Start a check only if its result can still be observed; do not claim unperformed verification. "
  end
  if host.live_boundary then closing = closing .. "Live harness revision: " .. host.harness_revision .. ". " end
  if h.policy.coding_budget_guidance and budget.token_threshold_remaining < h.config.max_total_tokens
    and budget.token_threshold_remaining <= math.floor(h.config.context_bytes / 4) then
    closing = closing .. "Token threshold is near: this response may be the last. "
      .. "Prefer a truthful final or partial report from observed evidence now; "
      .. "do not start more discovery unless it is essential and its result can still be reviewed. "
  end
  if state.native_final_bookkeeping_only then
    closing = closing .. "Only completion bookkeeping calls may execute in this final response. "
      .. "Workspace tool declarations remain for conversation continuity; new workspace calls will be refused. "
  elseif h.policy.coding_budget_guidance and not host.task_mode and (state.depth or 0) == 0 and withheld then
    if #definitions == 0 then
      closing = closing .. "No tools are offered in this response. Give a truthful final/partial text report "
        .. "from observed evidence; do not emit tool calls or claim unperformed checks. "
    else
      closing = closing .. "Only completion bookkeeping tools remain in this response. "
      if plan_finish_offered then
        closing = closing .. "Use plan.finish to close an active plan with observed evidence, or give a truthful final/partial text report. "
      else
        closing = closing .. "Use the offered completion tools or give a truthful final/partial text report from observed evidence. "
      end
    end
    closing = closing .. "No later response is reserved to interpret another workspace tool result. "
  end
  if budget.requests_remaining == 2 and (withheld or state.native_final_bookkeeping_only) then
    closing = closing .. "Only two responses remain; report observed results using the permitted completion path. "
  elseif budget.requests_remaining == 2 then
    closing = closing .. "Only two responses remain. Perform any necessary focused check now so its result can be observed before the final report. "
      .. "Avoid spending this response solely on planning or rediscovery. "
  elseif budget.requests_remaining == 1 then
    closing = closing .. "This is the last response; no later response is available to interpret new tool results. "
      .. "Report only observed results and give actionable handoff for unfinished or unverified work. "
    if h.policy.coding_budget_guidance and not host.task_mode then
      closing = closing .. "If a work plan is unfinished, use plan.finish with finish_status=partial, blocked, or failed and name the remaining tasks; do not claim completion. "
    end
    if host.task_mode then
      closing = closing .. "Use finish with partial/blocked when completion is not supported by the evidence. "
    end
    if withheld then
      closing = closing .. "Other tools are withheld only for this final response because their results could not be observed; "
        .. "do not report your granted capabilities as unavailable. "
    end
  end
  -- A note dropped before the next request stops that request's cache entry being
  -- reused, so a sent note stays in history and a new one is sent only when it says
  -- something new. Full stays silent until it carries guidance to act on.
  if h.policy.coding_budget_guidance and closing == "" and budget.requests_remaining > 16 then return end
  local signature = table.concat({ request_band(budget.requests_remaining),
    token_band(budget.token_threshold_remaining), planning, closing }, "|")
  local shared = request.messages[1] == state.messages[1]
  if shared and state.budget_note_signature == signature and note_in_history(state) then return end
  local budget_label = budget.broker_token_threshold_remaining ~= nil
    and "Worker/broker available budget" or "Worker-process budget"
  local note = string.format(
    budget_label .. ": %d model requests remain including this response; token stop threshold: %d remaining. "
      .. "These counts are as of this note; a later budget note replaces it. "
      .. "Research and compaction share this budget; a provider request may cross the token threshold. "
      .. "Group independent tool calls when useful. " .. planning .. closing .. "Reserve a response to report verified results. "
      .. "Do not skip checks or invent completion to fit the budget.",
    budget.requests_remaining, budget.token_threshold_remaining)
  -- Without compaction (Minimum) history cannot shrink: near the limit the note
  -- stays transient, costing cache rather than the task. A summary request is not
  -- the conversation and also stays transient.
  local fits = h.compact or #h.encode(state.messages) + #note + 64 <= h.config.context_bytes * 3 / 4
  if shared and fits then
    h.append_history_note(request, state, note)
    state.budget_note_signature, state.budget_note = signature, note
    h.save(state)
  else
    local messages = h.array({})
    for _, message in ipairs(request.messages) do table.insert(messages, message) end
    table.insert(messages, { role = "system", content = note })
    request.messages = messages
  end
end
