-- Optional parent policy, usable in Minimum or Standard through --plugin.
-- Advice only: preserve the native return, permissions, budgets and effects.
local h = hrns
if not h.delegate then return end
local pending, advised = false, false
local delegate = h.delegate
h.delegate = function(task, ...)
  -- A new attempt supersedes old advice even if it throws before returning.
  pending = false
  local result = delegate(task, ...)
  local returned = result.result
  pending = task.capabilities and task.capabilities.write == true
    and result.cleanup_confirmed == true and result.exit_code == 0
    and type(returned) == 'table' and returned.status == 'blocked'
    and type(returned.effects) == 'table' and #returned.effects == 0
    and type(returned.usage) == 'table' and returned.usage.usage_complete == true
    and returned.usage.estimated == false and returned.usage.unaccounted_requests == 0
  return result
end
h.on('before_request', function(request)
  if not pending or not h.tools.write then return end
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, {role='user', content=
    'The delegated writer returned blocked without observed effects. Your own permissions are unchanged. Inspect the current source, then implement or repair directly when feasible and use available verification within the remaining shared budget. Do not blindly retry the child or replay unknown effects. Preserve memory and pending work; report a concrete limitation if you cannot continue.'})
  request.messages = messages
  advised = true
end)
h.on('tool_end', function(event)
  if not event.is_error and (event.name == 'write' or event.name == 'edit') then pending = false end
end)
function h.delegation_recovery_status() return {pending=not not pending, advised=advised} end
