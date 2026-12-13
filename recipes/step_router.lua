-- hrns-plugin: adds
-- Recipe: step_router — cheap effort for exploration, full effort for changes.
-- After a reply that only read, listed or searched, the next request runs at the
-- lowest granted effort; after writes, edits or commands it returns to the default.
-- API: h.on("assistant"), h.resources.once, h.resources.ceilings.
local h = hrns
assert(h.resources, "step_router needs the Full resources module")
local rank = { none = 0, minimal = 1, low = 2, medium = 3, high = 4, xhigh = 5, max = 6 }
local cheapest
for _, effort in ipairs(h.resources.ceilings().efforts or {}) do
  if not cheapest or (rank[effort] or 9) < (rank[cheapest] or 9) then cheapest = effort end
end
local readonly = { read = true, read_many = true, list = true, find_paths = true,
  search = true, search_many = true, inspect_project = true, result_read = true, plan = true }
h.on("assistant", function(event)
  local calls = event.message and event.message.tool_calls
  if not cheapest or type(calls) ~= "table" or #calls == 0 then return end
  for _, call in ipairs(calls) do
    if not readonly[call["function"].name] then return end
  end
  h.resources.once({ reasoning_effort = cheapest })
end)
