local h = hrns

-- Append to history. A request copy holds history then transient advice; the note
-- goes between them, so dropping that advice later leaves this note in the prefix.
function h.append_history_note(request, state, content)
  local message = { role = "system", content = content }
  table.insert(state.messages, message)
  if request.messages == state.messages then return end
  local messages = h.array({})
  for i, item in ipairs(request.messages) do
    if i == #state.messages then table.insert(messages, message) end
    table.insert(messages, item)
  end
  if #request.messages < #state.messages then table.insert(messages, message) end
  request.messages = messages
end

local function stable_budget(state, request, allowed, tooling, conversation)
  local original_messages = request.messages
  for preparation = 1, 2 do
    if h.with_budget then h.with_budget(request, state) end
    if not host.live_boundary or not host.live_boundary(state) then break end
    assert(preparation < 2, "live policy kept changing during model preparation")
    request.messages = conversation and state.messages or original_messages
    if tooling then
      local tools = h.schemas(allowed,state)
      request.tools = #tools > 0 and tools or nil
    end
    for _, fn in ipairs(h.hooks.before_request or {}) do fn(request, state) end
  end
end

-- Working context: the parent's context_bytes, or a smaller runtime target chosen in Lua
-- (Full `h.resources.set{context_bytes=}` or a flow state). Never larger than the parent's.
local function base_context_limit()
  local target = h.resources and h.resources.context_target and h.resources.context_target()
  if math.type(target) == "integer" and target >= 8192 and target < h.config.context_bytes then return target end
  return h.config.context_bytes
end
-- Measured message bytes per provider input token for this live conversation.
-- Opaque tool/reasoning history can occupy more worker bytes than plain text.
local measured_density = setmetatable({}, {__mode="k"})
local function context_limit(state, conversation)
  local limit = base_context_limit()
  -- A finite token budget pays for the whole context on every request. Keep the
  -- working context small enough that about eight more full requests still fit
  -- (about 3 bytes per token), so large reads compact instead of ending the task.
  -- A Standard child keeps its parent-chosen context; the parent owns its budget.
  if not h.compact or not h.policy.pace_context or h.policy.pace_context == "none"
    or (host.task_mode and h.policy.pace_context ~= "all") then
    return limit
  end
  -- The first user request has no previous work to summarize. Apply the
  -- parent-selected ceiling directly until the conversation gains history.
  if conversation and #state.messages == 2
    and state.messages[1].role == "system" and state.messages[2].role == "user" then
    return limit
  end
  local budget = host.budget_status and host.budget_status()
  local remaining = budget and budget.token_threshold_remaining
  if type(remaining) == "number" and remaining > 0 then
    limit = math.min(limit, math.max(32768, math.floor(remaining * (measured_density[state] or 3) / 8)))
  end
  return limit
end

h.on("run_start", function(_, state)
  state.budget_note_signature, state.budget_note = nil, nil
end)

local function prepare(state, request, allow_compaction, allowed, conversation)
  local tooling = type(request.tools) == "table"
  stable_budget(state, request, allowed, tooling, conversation)
  if conversation and not h.policy.guidance then
    request.messages=state.messages
    if tooling then request.tools=h.schemas(allowed,state) end
  end
  if conversation and h.project_mcp_skill_history then
    request.messages = h.project_mcp_skill_history(request.messages, state)
  end
  local bytes = #h.encode(request.messages)
  local limit = context_limit(state, conversation)
  h.context_status = { bytes = bytes, limit = limit }
  if bytes <= limit then return end
  assert(allow_compaction and h.compact, "model conversation exceeds context limit")
  -- Reserve actual extension/advisory overhead, without dropping user input or
  -- tool pairs to make room. Extensions run again against the compacted history.
  -- A budget note in history may be summarized away and then sent again.
  local overhead = math.max(0, bytes - #h.encode(state.messages)) + #(state.budget_note or "") + 64
  h.auto_compact(state, limit - overhead - 256)
  request.messages = state.messages
  for _, fn in ipairs(h.hooks.before_request or {}) do fn(request, state) end
  stable_budget(state, request, allowed, tooling, conversation)
  if conversation and not h.policy.guidance then
    request.messages=state.messages
    if tooling then request.tools=h.schemas(allowed,state) end
  end
  if conversation and h.project_mcp_skill_history then
    request.messages = h.project_mcp_skill_history(request.messages, state)
  end
  bytes = #h.encode(request.messages)
  limit = context_limit(state, conversation)
  h.context_status = { bytes = bytes, limit = limit }
  assert(bytes <= limit,
    "request extensions still exceed context after compaction")
end
-- Retries reuse the exact request. Only explicit transient HTTP responses retry;
-- ambiguous transport failures stop, and tool effects are never retried here.
-- Client-side pacing shared by every request of this process (subagents too):
-- a 429 widens the gap between requests, each success halves it again.
local pace_ms = 0
local function sleep_split(delay)  -- host.sleep is bounded to 20 s per call
  while delay > 0 do
    local step = math.min(delay, 20000)
    host.sleep(step)
    delay = delay - step
  end
end
local function check_bundle_budget(request)
  local limits=host.bundle_limits
  if limits then
    local tools=request.tools or h.array({})
    local system=0
    for _,message in ipairs(request.messages or {}) do
      if message.role=="system" or message.role=="developer" then
        local content=message.content
        system=system+(type(content)=="string" and #content or #h.encode(content))
      end
    end
    assert(#tools<=limits.tools and #h.encode(tools)<=limits.bytes and system<=limits.system,
      "bundle request budget exceeded")
  end
end
local function request_ready(state, request, conversation)
  local hooks=h.hooks.request_ready
  if not hooks or #hooks==0 then return end
  local stable_messages = request.messages
  local stable_tools=request.tools
  for _,fn in ipairs(hooks) do fn(request,state) end
  if not h.policy.guidance then
    local decorated = request.messages
    request.messages,request.tools = stable_messages,stable_tools
    -- Keep the canonical history and schemas. Only transport the optional
    -- cache marker on a corresponding, unchanged user/tool observation.
    if type(decorated) == "table" and decorated ~= stable_messages then
      for i, original in ipairs(stable_messages) do
        local candidate = decorated[i]
        if type(candidate) == "table" and candidate._hrns_cache_breakpoint == true
          and (original.role == "user" or original.role == "tool")
          and candidate.role == original.role and candidate.content == original.content
          and candidate.tool_call_id == original.tool_call_id then
          local messages = h.array({})
          for index, message in ipairs(stable_messages) do messages[index] = message end
          local marked = {}
          for key, value in pairs(original) do marked[key] = value end
          marked._hrns_cache_breakpoint = true
          messages[i] = marked
          request.messages = messages
          break
        end
      end
    end
  end
  local bytes, limit = #h.encode(request.messages), context_limit(state, conversation)
  h.context_status = { bytes = bytes, limit = limit }
  assert(bytes <= limit, "request decoration exceeds context limit")
end
local function native_message(message)
  local items = message and message._hrns_responses_output
  for _, item in ipairs(type(items) == "table" and items or {}) do
    if item._hrns_anthropic_block ~= nil then return true end
  end
  return false
end
function h.has_native_history(state)
  for _, message in ipairs(state.messages or {}) do if native_message(message) then return true end end
  return false
end
local native_prefix_guidance = "署名付きセッションの送信内容が変わったため、/new で新しいセッションを始めてください。"
local function native_prefix_digest(request)
  local instructions={}
  for _,message in ipairs(request.messages or {}) do
    if message.role ~= "system" and message.role ~= "developer" then break end
    instructions[#instructions+1]=message
  end
  return host.text_sha256(h.encode({model=request.model or h.config.model,
    instructions=instructions,tools=request.tools or {}}))
end
local function retain_native_request_tail(state, request, response)
  if not native_message(response.message) or request.messages == state.messages or #request.messages < #state.messages then return end
  -- Keep only already-sent tail advice on a main-history continuation. Separate
  -- research/compaction requests must not replace the parent's selected history.
  for i, message in ipairs(state.messages) do
    if h.encode(message) ~= h.encode(request.messages[i]) then return end
  end
  for i = #state.messages + 1, #request.messages do table.insert(state.messages, request.messages[i]) end
end
function h.model(state, request, recover_context, allowed, summary_request)
  if h.provider_usage_stopped then error({kind="provider_usage_stop"},0) end
  -- A summary has its own bounded transcript, even though it shares the session budget.
  local conversation = recover_context or request.messages == state.messages
  prepare(state, request, recover_context, allowed, conversation)
  request_ready(state, request, conversation)
  local retries, rate_retries, rate_waited, recovered, output_continued = 0, 0, 0, false, false
  while true do
    if pace_ms > 0 then sleep_split(pace_ms) end
    -- Preparation/compaction and explicit retries can consume the last quantum
    -- request. Yield only before dispatch, never reinterpret a failed dispatch.
    if h.policy.iteration_yield and not host.task_mode and (state.depth or 0) == 0
      and h.iteration_yield_reason and h.hooks.before_inference and #h.hooks.before_inference > 0 then
      local budget = host.budget_status and host.budget_status()
      if budget and (budget.broker_halted == true or budget.broker_requests_remaining == 0 or budget.broker_token_threshold_remaining == 0) then
        error({kind="broker_budget_stop"},0)
      end
      local reason = h.iteration_yield_reason("before_inference", budget, state)
      if reason then error({kind="iteration_yield",reason=reason},0) end
    end
    -- Preparation or a policy hook may have caught a usage stop from a nested
    -- summary/research call. Never dispatch another request after that stop.
    if h.provider_usage_stopped then error({kind="provider_usage_stop"},0) end
    if h.has_native_history(state) then
      if type(host.text_sha256) ~= "function" or state.native_prefix_digest ~= native_prefix_digest(request) then
        error(native_prefix_guidance,0)
      end
    end
    check_bundle_budget(request)
    local response = host.complete(request)
    if not response.error then
      if conversation and not host.task_mode and (state.depth or 0) == 0 then
        local telemetry = response.telemetry or {}
        local bytes = telemetry.worker_input_bytes and telemetry.worker_input_bytes.messages
        local tokens = telemetry.input_tokens
        measured_density[state] = nil
        if response.estimated_usage == false and type(bytes) == "number" and type(tokens) == "number" and tokens > 0 then
          measured_density[state] = math.max(3, math.min(6, bytes / tokens))
        end
      end
      if native_message(response.message) and not state.native_prefix_digest then
        state.native_prefix_digest=native_prefix_digest(request)
        h.save(state)
      end
      pace_ms = pace_ms >= 100 and math.floor(pace_ms / 2) or 0
      if h.mark_delivered_edit_notice then h.mark_delivered_edit_notice(state, request) end
      retain_native_request_tail(state, request, response)
      return response
    end
    local failure = response.error
    if type(failure) ~= "table" then error(tostring(failure)) end
    if failure.kind == "usage_limit" then
      h.provider_usage_stopped=true
      error({kind="provider_usage_stop"},0)
    elseif failure.kind == "context" and recover_context and h.compact and not recovered then
      recovered = true
      h.auto_compact(state)
      request.messages = state.messages
      for _, fn in ipairs(h.hooks.before_request or {}) do fn(request, state) end
      prepare(state, request, false, allowed, conversation)
      request_ready(state, request, conversation)
      h.emit(state, { type = "context_recovery", requests = response.requests })
    elseif failure.kind == "output_limit" and summary_request then
      -- The compactor owns its retry budget and records the failed attempt.
      return response
    elseif failure.kind == "output_limit" and not output_continued then
      output_continued = true
      table.insert(state.messages, h.external_user("The previous model response reached its output limit before completion and was discarded. Continue the same task in smaller steps; do not claim that discarded work ran."))
      h.save(state)
      request.messages = state.messages
      for _, fn in ipairs(h.hooks.before_request or {}) do fn(request, state) end
      prepare(state, request, false, allowed, conversation)
      request_ready(state, request, conversation)
      h.emit(state, {type="output_limit_continue", requests=response.requests})
    elseif failure.rate_limited and rate_retries < 40 and rate_waited < 900000 then
      -- Shared gateways throttle under parallel load; wait it out within a
      -- bounded time budget (15 min waiting per request, at most 40 attempts)
      -- instead of failing the whole run on the first 429, and slow later requests.
      rate_retries = rate_retries + 1
      pace_ms = math.min(math.max(pace_ms * 2, h.config.retry_delay_ms * 4), 8000)
      local backoff = math.min(h.config.retry_delay_ms * 4 * 2 ^ math.min(rate_retries - 1, 8), 60000)
      local delay = math.min(math.max(tonumber(failure.retry_after_ms) or 0, backoff), 60000)
      rate_waited = rate_waited + delay
      h.emit(state, { type = "retry", attempt = rate_retries, delay_ms = delay, pace_ms = pace_ms, reason = failure.message })
      sleep_split(delay)
    elseif failure.retryable and retries < h.config.max_retries then
      retries = retries + 1
      local delay = math.min(h.config.retry_delay_ms * 2 ^ (retries - 1), 10000)
      h.emit(state, { type = "retry", attempt = retries, delay_ms = delay, reason = failure.message })
      host.sleep(delay)
    else
      if failure.kind == "budget" then
        error({kind="broker_budget_stop"}, 0)
      end
      if h.has_native_history(state) and type(failure.message)=="string"
        and failure.message:find("native thinking prefix changed",1,true) then
        error(native_prefix_guidance,0)
      end
      if conversation and recover_context and not host.task_mode and (state.depth or 0) == 0
        and failure.kind == "http" and failure.reason_code == "provider_invalid_request" then
        error({kind="provider_invalid_request", message=failure.message}, 0)
      end
      error(failure.message or failure.kind or "provider failure")
    end
  end
end
