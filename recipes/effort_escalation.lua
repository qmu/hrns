-- hrns-plugin: adds
-- Recipe: effort_escalation — think harder only right after something failed.
-- A failed tool call or a non-zero exit raises reasoning effort for the next request
-- only; calm steps stay at the cheap default. Needs a granted higher effort (Full).
-- API: h.on("tool_end"), h.resources.once, h.resources.ceilings.
local h = hrns
assert(h.resources, "effort_escalation needs the Full resources module")
local efforts = h.resources.ceilings().efforts or {}
local rank = { none = 0, minimal = 1, low = 2, medium = 3, high = 4, xhigh = 5, max = 6 }
local strongest
for _, effort in ipairs(efforts) do
  if not strongest or (rank[effort] or 0) > (rank[strongest] or 0) then strongest = effort end
end
h.on("tool_end", function(event, state)
  if not strongest or strongest == h.resources.ceilings().default_effort then return end
  local failed = event.is_error or (type(event.result) == "string" and event.result:match("^exit_code=[1-9]"))
  if failed then
    h.resources.once({ reasoning_effort = strongest })
    h.emit(state, { type = "resources", reason = "failure: next request at " .. strongest })
  end
end)
