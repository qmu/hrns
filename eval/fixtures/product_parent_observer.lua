-- Optional operator-owned evaluation instrumentation, not a Standard dependency.
local h = hrns
if not h.delegate then return end -- supervised children have no process API
local native = h.delegate
local returned = h.array({})
local function record(state, phase)
  host.write('parent-observation.json',h.encode({
    phase=phase,delegations=returned,plan=state and state.plan or h.array({}),
    parent_memory_preserved=state and state.task_prompt:find('PRODUCT_PARENT_MEMORY',1,true)~=nil or false,
    budget=host.budget_status(),
  }))
end
h.delegate = function(task)
  local selected=h.decode(h.encode(task))
  local result=native(task)
  table.insert(returned,{task=selected,returned=h.decode(h.encode(result))})
  record(nil,'after_delegate')
  return result
end
h.on('done',function(_,state)record(state,'done')end)
