-- Operator-owned startup adapter. Uses only the public Minimum extension API.
local h = hrns
local initialized = false
h.on('before_request', function(_, state)
  if initialized then return end
  initialized = true
  state.plan = h.array({
    {id='alpha',description='External dependency remains unavailable',status='pending'},
    {id='beta',description='Independent acceptance remains outstanding',status='in_progress'},
  })
end)
h.tool{name='check_candidate',description='Run the fixed independent workflow checks on exact source bytes.',
  parameters=h.object({path={type='string'}},{'path'}),run=function(a)return h.check_candidate(a.path)end}
h.tool{name='activate_candidate',description='Queue an independently accepted candidate at a safe boundary.',
  parameters=h.object({id={type='string'}},{'id'}),run=function(a)return h.activate_candidate(a.id)end}
h.tool{name='live_status',description='Inspect current live module revision.',
  parameters=h.object({}),run=function()return h.live_status()end}
h.tool{name='observe_workflow',description='Record current revision and pending plan for external verification.',
  parameters=h.object({}),run=function(_,ctx)
    local observation={live=h.live_status(),plan=ctx.state.plan,
      memory_preserved=ctx.state.task_prompt:find('DOGFOOD_PARENT_MEMORY',1,true)~=nil,
      budget=host.budget_status()}
    host.write('workflow-observation.json',h.encode(observation))
    return observation
  end}
