-- Native daemon scheduling policy. One bounded parent invocation per wake.
-- Operator replacements may also enqueue, archive terminal jobs and persist state.
return function(snapshot)
  local delay = 5
  local selected,ready_since,resumed
  for _,job in ipairs(snapshot.jobs) do
    if job.status == 'queued' then
      local remaining = (job.not_before or 0) - snapshot.now
      if remaining <= 0 then
        local continuation=job.goal_progress and job.goal_progress.iterations>0
        local ready=continuation and job.goal_progress.last_observed_at or (job.enqueued_at or 0)
        if not selected or ready<ready_since or (ready==ready_since and resumed and not continuation) then
          selected,ready_since,resumed=job,ready,continuation
        end
      else delay=math.min(delay,remaining) end
    end
  end
  if selected then return {job=selected.id,delay_secs=1} end
  -- Preserve unknown jobs; resume each report after owner loss, at most eight
  -- assessments across its recovery chain. Only unknown (never returned/blocked)
  -- recoveries can continue. Never replay a prompt or uncertain step.
  local state=snapshot.policy_state or {}
  local recovery=state.pipeline_recovery or {sequence=0,seen={},jobs={}}
  local used={}
  for _,existing in ipairs(snapshot.jobs) do used[existing.id]=true end
  -- Archived ids cannot be reused, so their reservation markers can be removed.
  for key in pairs(recovery.seen) do if not used[key] then recovery.seen[key]=nil end end
  for key in pairs(recovery.jobs) do if not used[key] then recovery.jobs[key]=nil end end
  for _,job in ipairs(snapshot.jobs) do
    local parent=recovery.jobs[job.id]
    -- Historical boolean markers have no chain count: retain their old bound.
    local continuing=type(parent)=='table' and type(parent.attempt)=='number'
      and parent.attempt>=1 and parent.attempt<8 and job.pipeline_resume
    if job.status=='unknown' and (not parent or continuing) then
      local previous=recovery.seen[job.id] or 0
      local index=previous+1
      local reports=continuing and {job.pipeline_resume} or (job.pipeline_reports or {})
      local report=reports[index]
      if report then
        local sequence=recovery.sequence
        local key
        repeat sequence=sequence+1;key='pipeline-recovery-'..sequence until not used[key]
        assert(sequence<=1000000000,'pipeline recovery sequence bound')
        recovery.sequence=sequence;recovery.seen[job.id]=index
        recovery.jobs[key]={attempt=continuing and parent.attempt+1 or 1}
        state.pipeline_recovery=recovery
        return {job=key,enqueue={id=key,pipeline_resume=report,prompt='Continue only verified pending pipeline work after interrupted job '..job.id..'; preserve the original outcome.'},
          state=state,delay_secs=1}
      end
    end
  end
  local recovery=state.harness_recovery or {sequence=0,seen={},jobs={}}
  local used={}
  for _,existing in ipairs(snapshot.jobs) do used[existing.id]=true end
  -- Archived ids cannot be reused, so their reservation markers can be removed.
  for key in pairs(recovery.seen) do if not used[key] then recovery.seen[key]=nil end end
  for key in pairs(recovery.jobs) do if not used[key] then recovery.jobs[key]=nil end end
  for _,job in ipairs(snapshot.jobs) do
    local parent=recovery.jobs[job.id]
    -- Historical boolean markers have no chain count: retain their old bound.
    local continuing=type(parent)=='table' and type(parent.attempt)=='number'
      and parent.attempt>=1 and parent.attempt<8 and job.harness_resume
    if job.status=='unknown' and (not parent or continuing) then
      local previous=recovery.seen[job.id] or 0
      local index=previous+1
      local reports=continuing and {job.harness_resume} or (job.harness_reports or {})
      local report=reports[index]
      if report then
        local sequence=recovery.sequence
        local key
        repeat sequence=sequence+1;key='harness-recovery-'..sequence until not used[key]
        assert(sequence<=1000000000,'pipeline recovery sequence bound')
        recovery.sequence=sequence;recovery.seen[job.id]=index
        recovery.jobs[key]={attempt=continuing and parent.attempt+1 or 1}
        state.harness_recovery=recovery
        return {job=key,enqueue={id=key,harness_resume=report,prompt='Continue only verified pending harness rounds after interrupted job '..job.id..'; preserve the original outcome.'},
          state=state,delay_secs=1}
      end
    end
  end
  return {delay_secs=math.max(1,delay)}
end
