-- hrns-plugin: adds
-- Recipe: session_keeper — log in again when a web session expires.
-- Seen in the fault-injected v1 run: after the portal's session expired, every download
-- answered 302 to the login page and the worker stopped. When a broker_http result is a
-- redirect to a login page or a 401/403, the next request carries a transient note: the
-- session expired, log in again with the same action, then repeat the failed request.
-- At most three notes per run, so a broken login cannot loop.
-- API: h.on("tool_end"), h.hooks.before_request, h.decode.
local h = hrns
local pending, notes = nil, 0
h.on("tool_end", function(event)
  if event.name ~= "broker_http" or type(event.result) ~= "string" then return end
  local ok, result = pcall(h.decode, event.result)
  if not ok or type(result) ~= "table" then return end
  local status = tonumber(result.status)
  local body = type(result.body) == "string" and result.body:lower() or ""
  local expired = status == 401 or status == 403 or ((status == 302 or status == 303) or body:find("session expired", 1, true))
    and (body:find("login", 1, true) or body:find("sign in", 1, true) or status == 302)
  if expired and notes < 3 then
    local args = h.decode(event.arguments or "{}") or {}
    pending = "The web session expired (status " .. tostring(status) .. " for " .. tostring(args.url) .. "). Log in again "
      .. "with the same action and form, then repeat the request that failed and continue with the remaining ones."
  end
end)
h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request)
  if not pending then return end
  local copy = {}
  for i, message in ipairs(request.messages) do copy[i] = message end
  table.insert(copy, { role = "user", content = pending })
  request.messages = copy
  notes = notes + 1
  pending = nil
end)
