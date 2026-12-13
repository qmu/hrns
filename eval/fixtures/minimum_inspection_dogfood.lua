-- Frozen operator adapter; candidate code cannot replace these root bindings.
local h = hrns
-- Supervised children do not inherit the parent's validation/live authority.
if not h.check_candidate then return end
-- This operator profile supplies only fixed validation execution. Keep its
-- capability in Rust, but do not advertise arbitrary commands to the model.
h.tools.exec = nil
local initialized, inspection = false, nil
local validations, last_validation, reconsidered = 0, nil, false
local validation_limit = 2
h.on('before_request',function(_,state)
 if not initialized then
  initialized=true
  state.plan=h.array({{id='remaining',description='Parent work remains',status='pending'}})
 end
end)
h.tool{name='check_candidate',description='Validate exact Lua bytes with the fixed external inspection checks. Rejection names failed checks; revise actionable defects and validate again within remaining allowance/budget before returning solely because validation failed.',
 parameters=h.object({path={type='string'}},{'path'}),run=function(a)
  if validations>=validation_limit then
   return {accepted=false,reason='operator_validation_budget_exhausted',attempts_remaining=0}
  end
  local result=h.check_candidate(a.path)
  validations=validations+1
  -- The operator allowance may be tighter than the core's defensive ceiling.
  result.core_attempts_remaining=result.attempts_remaining
  result.attempts_remaining=math.min(result.attempts_remaining,validation_limit-validations)
  last_validation=result
  return result
 end}
h.tool{name='activate_candidate',description='Queue an independently accepted exact source at a safe boundary.',
 parameters=h.object({id={type='string'}},{'id'}),run=function(a)return h.activate_candidate(a.id)end}
h.tool{name='live_status',description='Inspect the current managed revision and effective validation allowance.',
 parameters=h.object({}),run=function()
  local status=h.live_status()
  status.validation_budget={limit=validation_limit,attempts=validations,remaining=validation_limit-validations}
  return status
 end}
h.on('before_finish',function(state)
 local outcome=state.task_outcome
 if reconsidered or type(outcome)~='table' or outcome.status~='partial'
  or not last_validation or last_validation.reason~='validator_rejected'
  or validations>=validation_limit or host.budget_status().requests_remaining<6 then return end
 reconsidered=true
 return 'The last fixed validation rejected the candidate. Another validation and enough model requests remain for a focused correction. Inspect the failed checks and API, revise and revalidate when actionable. If unable to continue, return the concrete limit honestly; partial remains allowed. This reminder occurs only once and grants no extra budget.'
end)
local execute,agent=h.execute,h.agent
h.execute=function(call,...)
 local result,failed=execute(call,...)
 if call['function'].name=='inspect_project' then inspection={output=result,failed=failed,call_id=call.id} end
 return result,failed
end
h.agent=function(state,...)
 local result=agent(state,...)
 -- This runs after all model actions and managed completion hooks.
 host.write('extension-observation.json',h.encode({phase='after_agent_return',
  live=h.live_status(),budget=host.budget_status(),plan=state.plan,
  parent_memory=h.decode(state.task_prompt).parent_memory,inspection=inspection,
  finish_deferrals=state.finish_deferrals or 0}))
 return result
end
