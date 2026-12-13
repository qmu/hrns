-- hrns-plugin: adds
-- Recipe: approval_gate — a human approves changes and commands, one call at a time.
-- Writes, edits, appends and commands are denied until approved. Each denial records an
-- `approval_needed` event with a one-time code (the model cannot read session events:
-- tools refuse .hrns). The human approves by sending "APPROVE <code>" as a prompt in the
-- same session (the UI does this); only user-role prompts count, so the model cannot
-- approve itself. The next matching call then runs once. "DENY <code>" records a
-- refusal and keeps that exact operation blocked. Pending decisions live in the
-- saved session state; model retries do not send another notification.
-- API: h.on("before_tool"), h.hooks.before_request, h.emit, h.save,
-- host.approval_code (128 bits from the OS CSPRNG).
local h = hrns
local guarded = { write = true, edit = true, edit_many = true, apply_patch = true, append = true, exec = true }
local current

local function book(state)
  state.approvals = state.approvals or { pending = {}, granted = {}, denied = {} }
  state.approvals.denied = state.approvals.denied or {}
  return state.approvals
end

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request, state)
  if not state then return end
  current = state
  local approvals = book(state)
  local messages = state.messages or {}
  local message = messages[#messages]
  if message and message.role == "user" and type(message.content) == "string" then
    local action, found = message.content:match("^(%u+) (%x+)%f[^%x]")
    if action ~= "APPROVE" and action ~= "DENY" then found = nil end
    if found and #found ~= 32 then found = nil end
    local key = found and approvals.pending[found]
    if key then
      if action == "APPROVE" then
        approvals.granted[key] = (approvals.granted[key] or 0) + 1
      else
        approvals.denied[key] = true
        h.emit(state, { type = "approval_denied", tool = key:match("^(%S+)"), summary = h.truncate(key, 600) })
      end
      approvals.pending[found] = nil
      h.emit(state, { type = "approval_resolved", code = found, decision = action == "APPROVE" and "approved" or "denied" })
      h.save(state)
    end
  end
end)

h.on("before_tool", function(call)
  if not guarded[call.name] or not current then return true end
  local approvals = book(current)
  local key = call.name .. " " .. h.encode(call.arguments)
  if approvals.denied[key] then return false end
  if (approvals.granted[key] or 0) > 0 then
    approvals.granted[key] = approvals.granted[key] - 1
    h.save(current)
    return true
  end
  -- A model retry is still the same outstanding human decision. Keep the
  -- original code and avoid another notification until a user responds.
  for _, pending_key in pairs(approvals.pending) do
    if pending_key == key then return false end
  end
  local one = host.approval_code()
  approvals.pending[one] = key
  h.save(current)
  h.emit(current, { type = "approval_needed", tool = call.name, code = one, summary = h.truncate(key, 600) })
  return false
end)
