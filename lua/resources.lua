-- Full: runtime-elastic resources. The parent grants ceilings (config `elastic`);
-- Lua moves inside them per request. Rust re-validates every request option.
local h = hrns
local ceilings = h.config.elastic or { max_output_tokens = h.config.max_output_tokens, efforts = {}, models = {} }
local R = { current = {}, pending = nil, history = {}, policy = { expand_on_length = true, pace_effort = true } }
h.resources = R

local function contains(list, value)
  for _, item in ipairs(list or {}) do if item == value then return true end end
  return false
end

local function check(options)
  assert(type(options) == "table", "resource options must be a table")
  for key, value in pairs(options) do
    if key == "max_output_tokens" then
      assert(math.type(value) == "integer" and value >= 1 and value <= ceilings.max_output_tokens,
        "max_output_tokens outside the granted ceiling")
    elseif key == "reasoning_effort" then
      assert(contains(ceilings.efforts, value), "reasoning_effort not granted")
    elseif key == "model" then
      assert(contains(ceilings.models, value), "model not granted")
    elseif key == "context_bytes" then
      assert(math.type(value) == "integer" and value >= 8192 and value <= h.config.context_bytes,
        "context_bytes must be 8192..the parent's context_bytes")
    else
      error("unknown resource option: " .. tostring(key))
    end
  end
  return options
end

function R.ceilings() return ceilings end
function R.budget() return host.budget_status() end

function R.get()
  return {
    context_bytes = R.context_target(),
    max_output_tokens = R.current.max_output_tokens or h.config.max_output_tokens,
    reasoning_effort = R.current.reasoning_effort or ceilings.default_effort,
    model = R.current.model or ceilings.default_model,
  }
end

-- Persistent change for every later request; `reason` is kept for the run's record.
function R.set(options, reason)
  check(options)
  for key, value in pairs(options) do R.current[key] = value end
  table.insert(R.history, { set = options, reason = reason })
  if #R.history > 64 then table.remove(R.history, 1) end
end

-- One-request change (the next model request only), layered over `set`.
function R.once(options) R.pending = check(options) end

function R.reset() R.current, R.pending = {}, nil end

-- Working-context target used by compaction (Lua only; not a request option).
R.context_override = nil
function R.context_target() return R.context_override or R.current.context_bytes or h.config.context_bytes end

local function options_for_request()
  local merged = {}
  for key, value in pairs(R.current) do merged[key] = value end
  for key, value in pairs(R.pending or {}) do merged[key] = value end
  merged.context_bytes = nil
  if merged.max_output_tokens == h.config.max_output_tokens then merged.max_output_tokens = nil end
  if merged.reasoning_effort == ceilings.default_effort then merged.reasoning_effort = nil end
  if merged.model == ceilings.default_model then merged.model = nil end
  return next(merged) and merged or nil
end

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request)
  request.options = options_for_request()
end)

h.hooks.after_response = h.hooks.after_response or {}
table.insert(h.hooks.after_response, function(state, response)
  R.pending = nil
  if not R.policy.pace_effort then return end
  -- Spend less per request once most of the budget is gone.
  local budget = host.budget_status()
  local left = budget.token_threshold_remaining / math.max(1, h.config.max_total_tokens)
  if left < 0.25 and R.current.reasoning_effort and R.current.reasoning_effort ~= ceilings.default_effort then
    R.current.reasoning_effort = nil
    table.insert(R.history, { set = { reasoning_effort = ceilings.default_effort }, reason = "budget below 25%" })
    h.emit(state, { type = "resources", reason = "budget below 25%", now = R.get() })
  end
end)

-- A reply cut by the output limit: double the limit (up to the ceiling) and retry.
h.hooks.on_length = h.hooks.on_length or {}
table.insert(h.hooks.on_length, function(state, response)
  if not R.policy.expand_on_length then return false end
  local now = R.get().max_output_tokens
  if now >= ceilings.max_output_tokens then return false end
  local grown = math.min(now * 2, ceilings.max_output_tokens)
  R.set({ max_output_tokens = grown }, "reply cut by output limit")
  h.emit(state, { type = "resources", reason = "reply cut by output limit", now = R.get() })
  return true
end)
