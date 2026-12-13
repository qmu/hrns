-- hrns-plugin: adds
-- Shared helper for Clef recipes: a compact, bounded view of the run for a decision model.
local h = hrns
local M = {}
function M.view(state, extra)
  local recent = {}
  local messages = state.messages or {}
  for i = math.max(1, #messages - 5), #messages do
    local m = messages[i]
    local item = { role = m.role }
    if type(m.content) == "string" then item.text = h.truncate(m.content, 1200) end
    if type(m.tool_calls) == "table" then
      item.calls = {}
      for _, call in ipairs(m.tool_calls) do table.insert(item.calls, call["function"].name) end
    end
    table.insert(recent, item)
  end
  local view = { requirement = h.truncate(state.task_prompt or (messages[2] and messages[2].content) or "", 4000), recent = recent }
  for k, v in pairs(extra or {}) do view[k] = v end
  return view
end
function M.available()
  local b = host.budget_status()
  return (b.decision_calls_remaining or 0) > 0 and h.decision.clef_model ~= nil
end
hrns.clef_state = M
return M
