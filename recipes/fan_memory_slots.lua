-- hrns-plugin: policy
-- Parent-selected admission estimates, not an RSS limit or a memory guarantee.
-- Load before any recipe that seals tool definitions. Optional parent bootstrap:
-- hrns.fan_memory_slots={budget_mib=192,parent_mib=64,child_mib=64}
local h=hrns
assert(h.policy.full_delegation and h.tools.fan,'fan_memory_slots requires a Full coding parent')
local policy=h.fan_memory_slots or {budget_mib=192,parent_mib=64,child_mib=64}
local function integer(name,minimum)
 local value=policy[name]
 assert(math.type(value)=='integer' and value>=minimum and value<=1048576,'invalid fan memory admission '..name)
 return value
end
local budget=integer('budget_mib',0)
local parent=integer('parent_mib',0)
local child=integer('child_mib',1)
local ceiling=h.config.max_subagents
local slots=math.min(ceiling,math.max(0,math.floor((budget-parent)/child)))
h.config.max_subagents=slots
local note=string.format(' Parent-selected memory estimate admits at most %d Full children (%dMiB budget, %dMiB parent estimate, %dMiB/child reservation). This is count admission, not enforced RSS; use measured headroom and isolated resource limits where needed.',slots,budget,parent,child)
h.tools.fan.description=h.tools.fan.description..note
if h.tools.subagents then
 local tool=h.tools.subagents
 tool.description=tool.description..note
 local run=tool.run
 tool.run=function(a,ctx)
  assert(slots>0 and #a.tasks<=slots,'parent memory admission slots exhausted; no child started')
  return run(a,ctx)
 end
 if slots>0 then tool.parameters.properties.tasks.maxItems=slots end
end
-- Copy primitives: later edits to the bootstrap table cannot silently expand slots.
h.fan_memory_admission={slots=slots,parent_ceiling=ceiling,budget_mib=budget,parent_mib=parent,child_mib=child,hard_memory_limit=false}
