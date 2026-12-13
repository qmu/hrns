-- Appended to the root inspection adapter; uses the real public process API.
local h = hrns
if not h.delegate or not h.check_candidate then return end
local delegations = h.array({})
h.tool{name='delegate_feature',
 description='Delegate implementation to one real hrns child with selected memory. Workspace read/write without exec, four shared requests and 12000-token ceiling; no validation, live configuration or further delegation inherited. Treat returned claims as unverified and independently check source in the parent.',
 parameters=h.object({objective={type='string',maxLength=16000},
  memory={type='array',items={type='string'},maxItems=16}},{'objective','memory'}),
 run=function(a,ctx)
  assert((ctx.depth or 0)==0,'only root can delegate')
  local task={version=1,id='feature-writer',invocation_id='writer-1',objective=a.objective,
   memory=a.memory,capabilities={write=true,exec=false},limits={max_requests=4,max_total_tokens=12000}}
  local selected=h.decode(h.encode(task))
  local result=h.delegate(task)
  table.insert(delegations,{task=selected,returned=h.decode(h.encode(result))})
  return result
 end}
local agent=h.agent
h.agent=function(state,...)
 local result=agent(state,...)
 host.write('parent-extension-observation.json',h.encode({phase='after_agent_return',
  delegations=delegations,recovery_advised=h.delegation_recovery_status().advised,parent_memory=h.decode(state.task_prompt).parent_memory,
  budget=host.budget_status()}))
 return result
end
