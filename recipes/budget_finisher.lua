-- hrns-plugin: adds
-- Recipe: budget_finisher — land the plane before the budget runs out.
-- Seen in hard runs: a correct artifact, then the token threshold stops the worker before it
-- reports. When less than `share` of the token budget (or two requests) is left, each
-- request carries a transient note asking for a quick check and an honest finish. The
-- note is added to that request only; the saved conversation is unchanged.
-- API: h.hooks.before_request, host.budget_status.
local h = hrns
local share = 0.2
h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request, state)
  local budget = host.budget_status()
  local tokens_left = budget.token_threshold_remaining / math.max(1, h.config.max_total_tokens)
  if tokens_left >= share and budget.requests_remaining > 2 then return end
  local last = request.messages[#request.messages]
  if last and last.role == "user" and type(last.content) == "string" and last.content:find("^Budget nearly exhausted") then return end
  local copy = {}
  for i, message in ipairs(request.messages) do copy[i] = message end
  table.insert(copy, { role = "user", content = "Budget nearly exhausted (" .. budget.requests_remaining
    .. " requests, about " .. budget.token_threshold_remaining .. " tokens left). Do at most one quick check, "
    .. "then call finish now with an honest status: completed only if the work is done and checked, "
    .. "otherwise partial with what remains." })
  request.messages = copy
end)
