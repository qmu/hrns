-- Ordered native child orchestration. Reports never imply acceptance from exit alone.
local h=hrns
if not h.delegate then return end
local function array(value, maximum, label)
  assert(type(value)=='table' and #value<=maximum,label..' must be a bounded array')
  for key in pairs(value) do assert(type(key)=='number' and key==math.floor(key) and key>=1 and key<=#value,label..' must be an array') end
  return value
end
local function path(value)
  assert(type(value)=='string' and #value>0 and #value<=512 and value:sub(1,1)~='/'
    and value:sub(-1)~='/' and not value:find('%c') and not value:find('//'),'invalid pipeline path')
  for p in value:gmatch('[^/]+') do assert(p~='.' and p~='..' and p~='.hrns','invalid pipeline path') end
  return value
end
local function id(value)
  assert(type(value)=='string' and #value>0 and #value<=48 and not value:find('[^%w_-]'),'invalid pipeline id')
  return value
end
local function drive_id(value)
  return type(value)=='string' and #value>0 and #value<=256 and not value:find('[^%w_-]')
end

local function queued_binding(bindings,name,bytes,digest)
  if bindings==nil then return end
  local expected=bindings[name]
  assert(type(expected)=='table' and expected.bytes==bytes and expected.sha256==digest,
    'queued pipeline dependency changed before snapshot: '..name)
end

function h.validate_pipeline(spec,queued_bindings)
  spec=h.decode(h.encode(spec))
  for k in pairs(spec) do assert(k=='id' or k=='output_prefix' or k=='steps','unsupported pipeline field: '..k) end
  id(spec.id)
  local prefix=path(spec.output_prefix)
  array(spec.steps,16,'steps');assert(#spec.steps>0 and #spec.steps<=h.config.max_subagents,'pipeline exceeds child invocation limit')
  local seen,sources={},{}
  local source_bytes=0
  local action_catalog
  -- Freeze and validate every source and dependency before the first child.
  for index,step in ipairs(spec.steps) do
    for k in pairs(step) do
      assert(({id=true,objective=true,after=true,inputs=true,outputs=true,plugins=true,preset=true,
        memory=true,limits=true,write=true,model=true,image=true,remote=true,exec=true,
        external_effects=true,native_effect=true})[k],'unsupported pipeline step field: '..k..' (step '..tostring(step.id or index)..')')
    end
    id(step.id);assert(not seen[step.id],'duplicate step id')
    assert(type(step.objective)=='string' and #step.objective>0 and #step.objective<=8192,'step objective required')
    step.preset=step.preset or 'standard'
    assert(step.preset=='minimum' or step.preset=='standard' or step.preset=='full','invalid step preset')
    if step.model~=nil then
      local granted=false
      for _,model in ipairs(h.config.elastic.models) do if step.model==model then granted=true end end
      assert(type(step.model)=='string' and granted,'pipeline model not granted')
    end
    assert(step.write==nil or type(step.write)=='boolean','step write must be boolean')
    assert(step.exec==nil or type(step.exec)=='boolean','step exec must be boolean')
    if step.remote~=nil then
      assert(type(step.remote)=='string' and #step.remote>0 and #step.remote<=128,'invalid remote target name')
      local granted=false
      for _,name in ipairs(host.remote_targets or {}) do if name==step.remote then granted=true end end
      assert(granted,'remote target not configured by parent')
      assert(step.image==nil and not step.exec,'remote steps currently require no exec/image')
    end
    if step.image~=nil then
      local configured=false
      local docker=type(h.config.docker)=='table' and h.config.docker or {}
      for _,image in ipairs(docker.images or {}) do if step.image==image then configured=true end end
      assert(type(step.image)=='string' and configured,'pipeline image not configured by parent')
      assert(not host.external_exec,'native Docker conflicts with configured executor transport')
      if step.exec==nil then step.exec=true end
    end
    if step.exec then
      assert(step.image and host.allow_exec and step.write~=false,'pipeline exec requires image and parent write/exec capability')
    end
    if step.limits then
      assert(type(step.limits)=='table','step limits must be an object')
      local minimum={max_turns=1,max_requests=1,max_total_tokens=1,context_bytes=4096,tool_output_bytes=256,max_tool_calls=1}
      for key,value in pairs(step.limits) do
        assert(minimum[key] and type(value)=='number' and value==math.floor(value) and value>=minimum[key],'invalid pipeline limit')
      end
    end
    step.after=array(step.after or h.array({}),8,'after')
    local dependencies={}
    for _,dependency in ipairs(step.after) do
      assert(seen[dependency] and not dependencies[dependency],'dependencies must be unique earlier steps')
      dependencies[dependency]=true
    end
    step.inputs=array(step.inputs or h.array({}),16,'inputs')
    local input_names={}
    for _,input in ipairs(step.inputs) do
      for k in pairs(input) do assert(k=='from' or k=='to' or k=='step','unsupported pipeline input field') end
      path(input.from);path(input.to)
      assert(not input_names[input.to],'duplicate step input destination')
      input_names[input.to]=true
      if input.step then
        assert(dependencies[input.step] and seen[input.step][input.from],'input must name a declared dependency output')
      else
        assert(input.from~=prefix and input.from:sub(1,#prefix+1)~=prefix..'/','external input overlaps run storage')
      end
    end
    step.external_effects=array(step.external_effects or h.array({}),8,'external effects')
    local validations=step.external_effects
    if step.native_effect then
      local native=step.native_effect
      assert(type(native)=='table' and native.kind=='s3_create','unsupported native effect')
      for key in pairs(native) do assert(({kind=true,action=true,url=true,input=true})[key],'unsupported native effect field') end
      assert(type(host.pipeline_s3_effect)=='function' and type(host.action_journal_id)=='string','native S3 capability unavailable')
      assert(#step.inputs==1 and #step.external_effects==0,'native S3 requires one input and no other effects')
      assert(type(native.url)=='string' and native.url:match('^https://[^/]+/.+')
        and not native.url:find('?',1,true) and not native.url:find('#',1,true),'native S3 object URL required')
      validations={{kind='s3',action=native.action,url=native.url,input=native.input}}
    end
    local effect_urls={}
    for _,effect in ipairs(validations) do
      assert(type(effect)=='table','external effect must be an object')
      for key in pairs(effect) do
        assert(({kind=true,action=true,url=true,input=true,file_id=true,name=true,folder_id=true,
          token=true})[key],
          'unsupported external effect field')
      end
      assert(effect.kind=='s3' or effect.kind=='drive','unsupported external effect kind')
      assert(type(effect.action)=='string' and #effect.action>0 and #effect.action<=128,'invalid effect action')
      assert(type(effect.url)=='string' and #effect.url>0 and #effect.url<=2048
        and effect.url:match('^https://') and not effect.url:find('%c'),'invalid effect URL')
      if effect.kind=='drive' then
        assert(drive_id(effect.file_id) and drive_id(effect.folder_id),'invalid Drive effect ID')
        assert(type(effect.name)=='string' and #effect.name>0 and #effect.name<=256
          and not effect.name:find('%c'),'invalid Drive effect name')
        assert(effect.token==nil or (type(effect.token)=='string' and #effect.token>0
          and #effect.token<=64 and not effect.token:find('[^%w_]')),
          'invalid Drive token secret name')
        assert(not effect.url:find('?',1,true) and not effect.url:find('#',1,true)
          and effect.url:sub(-1)~='/','Drive effect URL must be a query-free files base')
      else
        assert(effect.file_id==nil and effect.folder_id==nil and effect.name==nil
          and effect.token==nil,
          'S3 effect has Drive-only fields')
      end
      assert(input_names[effect.input]==true,'external effect must name a declared step input')
      local effect_target=effect.kind..':'..effect.url..':'..(effect.file_id or '')
      assert(not effect_urls[effect_target],'duplicate external effect target')
      effect_urls[effect_target]=true
      assert(host.has_secret_broker and host.allow_exec,'external effects require a parent secret broker')
      if not action_catalog then
        local listed=host.exec({'hrns-broker',h.encode({operation='list_actions'})},60)
        assert(listed.exit_code==0 and not listed.truncated,'external effect action catalog unavailable')
        action_catalog=h.decode(listed.stdout).actions
        array(action_catalog,128,'external effect actions')
      end
      local configured=false
      for _,action in ipairs(action_catalog) do
        local authentication_ok=effect.kind=='s3' and action.authentication=='s3_sigv4'
          or effect.kind=='drive' and (effect.token and action.authentication==nil
            or not effect.token and action.authentication=='oauth_refresh')
        local placeholder_ok=effect.token==nil
        if effect.token then
          for _,placeholder in ipairs(action.placeholders or {}) do
            if placeholder==effect.token then placeholder_ok=true end
          end
        end
        if action.name==effect.action and authentication_ok and placeholder_ok then
          for _,origin in ipairs(action.origins or {}) do
            if effect.url:sub(1,#origin+1)==origin..'/' then configured=true end
          end
        end
      end
      assert(configured,effect.kind=='s3'
        and 'external effect requires a configured S3 signing action and origin'
        or 'external effect requires a configured OAuth or granted static-token action and origin')
    end
    step.outputs=array(step.outputs or h.array({}),16,'outputs')
    local declared={}
    for _,output in ipairs(step.outputs) do path(output);assert(not declared[output],'duplicate step output');declared[output]=true end
    step.memory=array(step.memory or h.array({}),16,'memory')
    assert(#step.memory+#step.after<=16,'handoffs exceed memory slots')
    local memory_bytes=0
    for _,memory in ipairs(step.memory) do assert(type(memory)=='string','memory must be text');memory_bytes=memory_bytes+#memory end
    assert(memory_bytes<=4096,'explicit pipeline memory exceeds 4096 bytes')
    step.plugins=array(step.plugins or h.array({}),4,'plugins')
    if step.native_effect then
      assert(#step.outputs==0 and #step.plugins==0 and not step.exec and step.model==nil
        and step.image==nil and step.remote==nil and #step.memory==0 and step.limits==nil,
        'native S3 effect cannot run a child, model, plugin or output command')
    end
    local selected,bytes=h.array({}),0
    for _,plugin in ipairs(step.plugins) do
      local name=path(plugin)
      local source=host.read(name);bytes=bytes+#source;source_bytes=source_bytes+#source
      assert(bytes<=16384 and source_bytes<=65536,'pipeline source snapshot limit exceeded')
      if queued_bindings~=nil then queued_binding(queued_bindings,name,#source,host.text_sha256(source)) end
      table.insert(selected,source)
    end
    sources[index]=selected
    seen[step.id]=declared
  end
  return spec,sources
end

-- Read-only remote observation. A matching object says nothing about other
-- possible effects; a failed/missing response never licenses a replay.
local function verify_step_effects(step,row)
  local checks=h.array({})
  local function broker(request)
    local sent,result=pcall(host.exec,{'hrns-broker',h.encode(request)},60)
    if not sent or result.exit_code~=0 or result.truncated then
      return nil, sent and (result.outcome_unknown or result.timed_out or result.truncated) or true, sent and type(result)=="table" and result.action_receipt or nil
    end
    local parsed,observed=pcall(h.decode,result.stdout)
    if not parsed or type(observed)~='table' then return nil,true end
    return observed,nil,observed.action_receipt
  end
  for _,effect in ipairs(step.external_effects or {}) do
    local input
    for index,declared in ipairs(step.inputs) do
      if declared.to==effect.input then input=row.inputs and row.inputs[index] end
    end
    local check={kind=effect.kind,input=effect.input,verified=false}
    table.insert(checks,check)
    if type(input)~='table' or type(input.from)~='string' or type(input.sha256)~='string' then
      check.reason='recorded input unavailable'
      return false,checks
    end
    local ok,local_receipt=pcall(host.file_receipt,input.from)
    if not ok or local_receipt.sha256~=input.sha256 then
      check.reason='source bytes changed or unavailable'
      return false,checks
    end
    local headers=effect.token and {Authorization='Bearer {{'..effect.token..'}}'} or nil
    if effect.kind=='drive' and not effect.token then
      local authenticated,unknown,receipt=broker({operation='authenticate',action=effect.action})
      check.authentication_observation=receipt
      if not authenticated or authenticated.authenticated~=true then
        check.reason='Drive authentication unavailable';check.outcome_unknown=unknown or false
        return false,checks
      end
    end
    local media_url=effect.kind=='drive'
      and effect.url..'/'..effect.file_id..'?alt=media&supportsAllDrives=true' or effect.url
    local request={operation='read_back',action=effect.action,url=media_url,
      expected_sha256=input.sha256,headers=headers}
    local observed,unknown,receipt=broker(request)
    check.readback_observation=receipt
    if not observed then
      check.reason='remote read-back unavailable'
      check.outcome_unknown=unknown or false
      return false,checks
    end
    check.status=observed.status
    check.bytes=observed.bytes
    check.sha256=observed.sha256
    check.verified=observed.status==200 and observed.verified==true
      and observed.bytes==local_receipt.bytes and observed.sha256==input.sha256
    if not check.verified then
      check.reason='remote bytes not verified'
      return false,checks
    end
    if effect.kind=='drive' then
      local metadata_url=effect.url..'/'..effect.file_id..'?fields=id,name,parents&supportsAllDrives=true'
      local metadata
      metadata,unknown,receipt=broker({operation='read_back',action=effect.action,url=metadata_url,
        headers=headers})
      check.metadata_observation=receipt
      if not metadata then
        check.verified=false;check.reason='Drive metadata read-back unavailable'
        check.outcome_unknown=unknown or false
        return false,checks
      end
      check.metadata_status=metadata.status
      local parsed,file=false,nil
      if type(metadata.body)=='string' then parsed,file=pcall(h.decode,metadata.body) end
      check.verified=metadata.status==200 and type(file)=='table' and file.id==effect.file_id
        and file.name==effect.name and type(file.parents)=='table' and #file.parents==1
        and file.parents[1]==effect.folder_id or false
      check.name_match=type(file)=='table' and file.name==effect.name or false
      check.parent_match=type(file)=='table' and type(file.parents)=='table'
        and #file.parents==1 and file.parents[1]==effect.folder_id or false
      if not check.verified then
        check.reason='Drive identity or placement not verified'
        return false,checks
      end
    end
  end
  return true,checks
end

local function unresolved_execution(receipts)
  for _,receipt in ipairs(array(receipts or h.array({}),128,'executor receipts')) do
    assert(type(receipt)=='table','invalid executor receipt')
    if receipt.outcome_unknown==true or (type(receipt.action_receipt)=='table'
      and receipt.action_receipt.last_outcome=='unknown') then return true end
  end
  return false
end

local function execute_pipeline(spec,sources,ctx,report,first)
  local run=report.run
  local input_receipts={}
  for _,receipt in ipairs(report.identity.inputs) do input_receipts[receipt.path]=receipt end
  local function save()
    report.checkpoint_budget=host.budget_status();report.checkpoint_owner=report.owner
    if report.resumptions and #report.resumptions>0 then
      report.resumptions[#report.resumptions].budget_after=host.budget_status()
    end
    host.write(run..'/report.json',h.encode(report))
  end
  local manifests,handoffs={},{}
  for index=1,first-1 do
    local row=report.steps[index]
    manifests[row.id]=row.manifest;handoffs[row.id]=row.handoff
  end
  for index=first,#spec.steps do
    local step=spec.steps[index]
    local row=report.steps[index]
    local inputs,outputs,memory=h.array({}),h.array({}),h.decode(h.encode(step.memory))
    for _,dependency in ipairs(step.after) do
      table.insert(memory,'Unverified handoff from step '..dependency..': '..h.truncate(handoffs[dependency] or '',384))
    end
    for _,input in ipairs(step.inputs) do
      if input.step then
        local artifact=manifests[input.step][input.from]
        table.insert(inputs,{from=artifact.path,to=input.to,sha256=artifact.sha256})
      else table.insert(inputs,{from=input.from,to=input.to,sha256=input_receipts[input.from].sha256}) end
    end
    for n,output in ipairs(step.outputs) do table.insert(outputs,{from=output,to=run..'/'..step.id..'/output-'..n}) end
    -- Persist the exact child invocation identity before any delegated effect.
    -- Include the run and resumption so different pipeline runs cannot collide.
    row.invocation_id=host.text_sha256(run..':'..step.id..':'..(step.native_effect and 'native-s3-create-v1' or tostring(report.resume_count or 0)))
    row.status='running';row.inputs=inputs;save()
    h.emit(ctx.state,{type='pipeline_step',step=step.id,status='running',report=run..'/report.json'})
    if step.native_effect then
      local ok,result=pcall(host.pipeline_s3_effect,'create',run..'/report.json',step.id)
      if ok and (result.state=='created' or result.state=='already_issued') then
        ok,result=pcall(host.pipeline_s3_effect,'read_back',run..'/report.json',step.id)
      end
      row.native_observation=ok and result or nil
      row.status=ok and result.verified==true and 'completed' or 'unknown'
      row.error=not ok and h.truncate(tostring(result),1024) or nil
      row.artifacts_complete=ok and result.verified==true or false;row.artifacts=h.array({})
    else
    local ok,result=pcall(h.delegate,{version=1,id=step.id,invocation_id=row.invocation_id,
      objective=step.objective,memory=memory,limits=step.limits,
      capabilities={write=step.write~=false,exec=step.exec or false}},
      {inputs=inputs,outputs=outputs},{preset=step.preset,plugins=sources[index],model=step.model,image=step.image,remote=step.remote})
    if not ok then
      row.status='unknown';row.error=h.truncate(tostring(result),1024)
    else
      row.child_status=result.result.status;row.handoff=result.result.handoff
      row.child_summary=result.result.summary
      row.artifacts_complete=result.artifacts_complete;row.artifacts=result.artifacts
      row.deployment=result.deployment;row.model_receipt=result.model_receipt
      row.executor_receipts=result.executor_receipts or h.array({})
      row.backend=result.backend;row.remote_receipt=result.remote_receipt
      row.status=result.result.status
      if row.status=='completed' and not result.artifacts_complete then row.status='artifact_failed' end
      row.error=result.artifact_error
      -- Child completion and exported bytes do not resolve a parent's unknown
      -- external effect. Keep its operation reference and stop the suffix.
      if unresolved_execution(row.executor_receipts) then
        row.status='unknown';row.error='delegated execution has an unresolved outcome'
      end
    end
    end
    if row.status~='completed' then
      report.status=index>1 and 'partial' or 'failed';report.stopped_at=step.id
      report.budget_after=host.budget_status();save()
      h.emit(ctx.state,{type='pipeline_step',step=step.id,status=row.status,report=run..'/report.json'})
      return report
    end
    local manifest={}
    for n,output in ipairs(step.outputs) do manifest[output]=row.artifacts[n] end
    row.manifest=manifest
    if #step.external_effects>0 then
      local verified,checks=verify_step_effects(step,row)
      row.external_effect_checks=checks
      if not verified then
        row.status='effect_unverified'
        report.status=index>1 and 'partial' or 'failed';report.stopped_at=step.id
        report.budget_after=host.budget_status();save()
        h.emit(ctx.state,{type='pipeline_step',step=step.id,status=row.status,report=run..'/report.json'})
        return report
      end
    end
    manifests[step.id]=manifest;handoffs[step.id]=row.handoff
    save()
    h.emit(ctx.state,{type='pipeline_step',step=step.id,status=row.status,report=run..'/report.json'})
  end
  report.status='completed';report.budget_after=host.budget_status();save()
  return report
end

function h.run_pipeline(spec,ctx,source_path,on_created,queued_bindings)
  local document=h.decode(h.encode(spec))
  assert((ctx.depth or 0)==0 and not host.read_only,'pipeline requires a writable parent')
  local sources
  spec,sources=h.validate_pipeline(spec,queued_bindings)
  local prefix=spec.output_prefix
  ctx.state.delegation_sequence=(ctx.state.delegation_sequence or 0)+1
  h.save(ctx.state)
  local run=prefix..'/'..spec.id..'-'..ctx.state.id..'-'..ctx.state.delegation_sequence
  assert(not pcall(host.read,run..'/report.json'),'pipeline report already exists')
  if host.record_pipeline_intent then host.record_pipeline_intent(run..'/report.json') end
  local report={kind='native_pipeline_v1',id=spec.id,status='running',run=run,
    steps=h.array({}),budget_before=host.budget_status(),automatic_replay=false,
    identity={version=1,inputs=h.array({})},owner=host.workspace_owner(),policy=host.pipeline_policy()}
  for _,step in ipairs(spec.steps) do if step.native_effect then report.action_journal_id=host.action_journal_id end end
  local input_receipts={}
  local input_bytes=0
  for _,step in ipairs(spec.steps) do
    for _,input in ipairs(step.inputs) do
      if not input.step and not input_receipts[input.from] then
        local receipt=host.file_receipt(input.from)
        queued_binding(queued_bindings,input.from,receipt.bytes,receipt.sha256)
        input_bytes=input_bytes+receipt.bytes
        assert(input_bytes<=67108864,'pipeline external inputs exceed 64 MiB')
        input_receipts[input.from]=receipt
        table.insert(report.identity.inputs,receipt)
      end
    end
  end
  for index,step in ipairs(spec.steps) do
    local plugins=h.array({})
    for n,source in ipairs(sources[index]) do
      local snapshot=run..'/'..step.id..'/plugin-'..n..'.lua'
      host.write(snapshot,source)
      local receipt=host.file_receipt(snapshot)
      assert(receipt.sha256==host.text_sha256(source),'pipeline snapshot changed before dispatch')
      table.insert(plugins,{path=step.plugins[n],source_snapshot=snapshot,sha256=receipt.sha256,bytes=receipt.bytes})
    end
    table.insert(report.steps,{id=step.id,status='pending',plugins=plugins,requested=h.decode(h.encode({
      preset=step.preset,model=step.model,inherits_model=step.model==nil,
      remote=step.remote,image=step.image,exec=step.exec or false,limits=step.limits
    }))})
  end
  report.specification={path=source_path,document=document}
  local function save() host.write(run..'/report.json',h.encode(report)) end
  save()
  if host.record_pipeline then host.record_pipeline(run..'/report.json') end
  if on_created then on_created(run..'/report.json') end
  return execute_pipeline(spec,sources,ctx,report,1)
end

-- Reconcile recorded outcomes without rewriting the record or dispatching children.
local function reconcile_pipeline(report_path,native_checks)
  path(report_path)
  local report=h.decode(host.read(report_path))
  assert(report.kind=='native_pipeline_v1','unsupported pipeline report')
  local run=path(report.run)
  assert(report_path==run..'/report.json','pipeline report location mismatch')
  local specification=report.specification and report.specification.document
  assert(type(specification)=='table','recorded pipeline specification required')
  local steps=array(specification.steps,16,'recorded specification steps')
  local rows=array(report.steps,16,'recorded steps')
  assert(#steps>0 and #steps==#rows,'recorded step count mismatch')
  local result={kind='native_pipeline_reconciliation_v1',report=report_path,run=run,
    recorded_status=report.status,steps=h.array({}),verified_prefix=0,
    automatic_replay=false,external_effects_verified=false,bytes_checked=0}
  local seen,blocked,ended,waiting={},false,false,false
  for index,step in ipairs(steps) do
    id(step.id);assert(not seen[step.id],'duplicate recorded step id');seen[step.id]=true
    local row=rows[index]
    assert(row.id==step.id,'recorded step identity mismatch')
    local observed={id=step.id,recorded_status=row.status,checks=h.array({})}
    if type(step.external_effects)=='table' and #step.external_effects>0 then
      observed.external_effects='requires_remote_readback'
    end
    table.insert(result.steps,observed)
    if step.native_effect and row.status~='pending' then
      if ended or (row.status~='completed' and row.status~='running' and row.status~='unknown') then
        observed.status='inconsistent';blocked=true
      else
        local check=native_checks and native_checks[index]
        if check and check.verified==true then
          observed.status='native_effect_verified'
          if not blocked and not waiting then result.verified_prefix=index end
        else observed.status='native_readback_required';waiting=true end
        if row.status~='completed' then ended=true end
      end
    elseif row.status=='completed' or row.status=='effect_unverified' then
      observed.status=row.status=='completed' and 'artifacts_verified' or 'external_effect_unverified'
      -- Older reports may say completed despite a parent-observed unknown.
      -- Reconciliation must apply the same barrier as fresh execution.
      if unresolved_execution(row.executor_receipts) then
        observed.status='unknown';observed.unresolved_execution=true
      end
      if ended or row.child_status~='completed' or row.artifacts_complete~=true then observed.status='inconsistent' end
      if row.status=='effect_unverified' and (type(step.external_effects)~='table'
        or #step.external_effects==0 or type(row.external_effect_checks)~='table'
        or #row.external_effect_checks~=#step.external_effects) then observed.status='inconsistent' end
      local outputs=array(step.outputs or h.array({}),16,'recorded outputs')
      local manifest=row.manifest
      local expected={}
      for n,output in ipairs(outputs) do
        path(output);assert(not expected[output],'duplicate recorded output');expected[output]=true
        local receipt=type(manifest)=='table' and manifest[output]
        local expected_path=run..'/'..step.id..'/output-'..n
        local valid=type(receipt)=='table' and receipt.path==expected_path and type(receipt.sha256)=='string'
          and #receipt.sha256==64 and not receipt.sha256:find('[^0-9a-f]')
        local ok,actual=false,nil
        if valid then ok,actual=pcall(host.file_receipt,expected_path) end
        local matches=ok and actual.sha256==receipt.sha256 and (receipt.bytes==nil or receipt.bytes==actual.bytes)
        if ok then result.bytes_checked=result.bytes_checked+actual.bytes end
        assert(result.bytes_checked<=67108864,'pipeline reconciliation exceeds 64 MiB')
        table.insert(observed.checks,{path=output,artifact=expected_path,passed=matches or false,
          actual=ok and actual or nil,error=not ok and actual and h.truncate(tostring(actual),256) or nil})
        if not matches and observed.status~='inconsistent' then observed.status='artifact_invalid' end
      end
      if type(manifest)~='table' then observed.status='inconsistent'
      else for output in pairs(manifest) do if not expected[output] then observed.status='inconsistent' end end end
      if (observed.status=='artifacts_verified' or observed.status=='external_effect_unverified')
        and not blocked then if not waiting then result.verified_prefix=index end
      else blocked=true end
    elseif row.status=='pending' then
      ended=true;observed.status='pending'
      if not blocked and not result.next_pending_step then result.next_pending_step=step.id end
    else
      ended=true;blocked=true
      observed.status=(row.status=='running' or row.status=='unknown') and 'unknown' or 'recorded_failure'
    end
  end
  result.owner={status='unavailable'}
  result.previous_owner_absent=false
  if report.owner~=nil then
    local ok,owner=pcall(host.workspace_owner,report.owner)
    if ok then result.owner=owner end
    result.previous_owner_absent=ok and owner.status=='previous_owner_absent' or false
    if not ok or owner.status=='foreign_workspace' or owner.status=='unavailable' then blocked=true end
  end
  result.identity_verified=false
  result.identity={status='unavailable',inputs=h.array({}),plugins=h.array({})}
  if report.identity~=nil then
    assert(report.identity.version==1,'unsupported pipeline identity version')
    local receipts=array(report.identity.inputs,256,'recorded external inputs')
    local declared,observed={},{}
    for _,step in ipairs(steps) do
      for _,input in ipairs(array(step.inputs or h.array({}),16,'recorded inputs')) do
        if not input.step then declared[path(input.from)]=true end
      end
    end
    local valid=true
    local function check(receipt,expected_path)
      local supported=type(receipt)=='table' and receipt.path==expected_path
        and type(receipt.sha256)=='string' and #receipt.sha256==64 and not receipt.sha256:find('[^0-9a-f]')
        and type(receipt.bytes)=='number' and receipt.bytes>=0
      local ok,actual=false,nil
      if supported then ok,actual=pcall(host.file_receipt,path(expected_path)) end
      if ok then result.bytes_checked=result.bytes_checked+actual.bytes end
      assert(result.bytes_checked<=67108864,'pipeline reconciliation exceeds 64 MiB')
      local matches=ok and actual.sha256==receipt.sha256 and actual.bytes==receipt.bytes
      return {path=expected_path,passed=matches or false,actual=ok and actual or nil}
    end
    for _,receipt in ipairs(receipts) do
      local expected=type(receipt)=='table' and receipt.path
      assert(type(expected)=='string','invalid recorded external input')
      local duplicate=observed[expected]
      observed[expected]=true
      local checked=check(receipt,expected)
      checked.passed=checked.passed and declared[expected]==true and not duplicate
      valid=valid and checked.passed
      table.insert(result.identity.inputs,checked)
    end
    for expected in pairs(declared) do
      if not observed[expected] then valid=false;table.insert(result.identity.inputs,{path=expected,passed=false}) end
    end
    for index,step in ipairs(steps) do
      local declared_plugins=array(step.plugins or h.array({}),4,'recorded plugins')
      local plugins=array(rows[index].plugins or h.array({}),4,'recorded plugin receipts')
      valid=valid and #declared_plugins==#plugins
      for n,original in ipairs(declared_plugins) do
        path(original)
        local receipt=plugins[n] or {}
        local snapshot=run..'/'..step.id..'/plugin-'..n..'.lua'
        local fixed={path=snapshot,sha256=receipt.sha256,bytes=receipt.bytes}
        local captured=check(fixed,snapshot)
        local current=check({path=original,sha256=receipt.sha256,bytes=receipt.bytes},original)
        local matches=receipt.path==original and receipt.source_snapshot==snapshot and captured.passed and current.passed
        valid=valid and matches
        table.insert(result.identity.plugins,{step=step.id,path=original,source_snapshot=snapshot,
          passed=matches or false,snapshot=captured,current=current})
      end
    end
    result.identity_verified=valid or false
    result.identity.status=valid and 'verified' or 'changed_or_invalid'
    blocked=blocked or not valid
  end
  if blocked then result.status='blocked';result.next_pending_step=nil
  elseif waiting then result.status='native_readback_required'
  elseif result.verified_prefix==#steps then result.status='artifacts_verified'
  else result.status='pending' end
  return result
end

function h.reconcile_pipeline(report_path) return reconcile_pipeline(report_path) end

function h.resume_pipeline(report_path,ctx)
  assert((ctx.depth or 0)==0 and not host.read_only,'pipeline resume requires a writable parent')
  path(report_path)
  local original=host.read(report_path)
  local report=h.decode(original)
  local assessment=h.reconcile_pipeline(report_path)
  local native_checks={}
  if assessment.status=='native_readback_required' then
    if not assessment.identity_verified or report.policy~=host.pipeline_policy()
      or (not assessment.previous_owner_absent and not (report.status=='completed' and assessment.owner.status=='current_owner')) then
      return {status='blocked',reason='native recovery identity, policy or ownership unavailable',automatic_replay=false}
    end
    for index,step in ipairs(report.specification.document.steps) do
      if step.native_effect and report.steps[index].status~='pending' then
        local ok,check=pcall(host.pipeline_s3_effect,'read_back',report_path,step.id)
        if not ok or check.verified~=true then
          return {kind='native_pipeline_resume_v1',status='blocked',reason='native effect is not freshly verified',
            step=step.id,observation=ok and check or nil,automatic_replay=false}
        end
        native_checks[index]=check
      end
    end
    assessment=reconcile_pipeline(report_path,native_checks)
  end
  if report.status=='completed' and assessment.status=='artifacts_verified' and assessment.identity_verified then return report end
  if assessment.status=='blocked' or not assessment.identity_verified or not assessment.previous_owner_absent then
    return {kind='native_pipeline_resume_v1',status='blocked',reason='pipeline state, identity or previous ownership is not verified',reconciliation=assessment,automatic_replay=false}
  end
  if report.policy~=host.pipeline_policy() then
    return {kind='native_pipeline_resume_v1',status='blocked',reason='execution binary or policy differs',automatic_replay=false}
  end
  if report.status=='completed' then return report end
  local spec,sources=h.validate_pipeline(report.specification.document)
  for index,selected in ipairs(sources) do
    for n,source in ipairs(selected) do
      assert(host.text_sha256(source)==report.steps[index].plugins[n].sha256,'captured pipeline source differs')
    end
  end
  local first=assessment.verified_prefix+1
  for index=1,first-1 do
    if #spec.steps[index].external_effects>0 then
      local verified,checks=verify_step_effects(spec.steps[index],report.steps[index])
      if not verified then
        return {kind='native_pipeline_resume_v1',status='blocked',
          reason='completed step external effects are not verified',step=spec.steps[index].id,
          external_effect_checks=checks,automatic_replay=false}
      end
      if report.steps[index].status=='effect_unverified' then
        report.steps[index].status='completed'
        report.steps[index].external_effect_checks=checks
      end
    end
  end
  for index=first,#spec.steps do assert(report.steps[index].status=='pending','only pending pipeline steps may continue') end
  report.resumptions=array(report.resumptions or h.array({}),8,'resumptions')
  assert(#report.resumptions<8,'pipeline resumption limit reached')
  assert(host.read(report_path)==original,'pipeline report changed during reconciliation')
  if host.record_pipeline then host.record_pipeline(report_path) end
  local archive=report.run..'/resume-'..(#report.resumptions+1)..'-before.json'
  local listing=host.files(report.run)
  assert(not listing.truncated,'pipeline archive listing exceeds bounds')
  local archived=false
  for _,entry in ipairs(listing.paths) do if entry==archive then archived=true end end
  if archived then
    if host.read(archive)~=original then
      return {kind='native_pipeline_resume_v1',status='blocked',reason='conflicting resumption archive',automatic_replay=false}
    end
  else host.write(archive,original) end
  for index,check in pairs(native_checks) do
    local row=report.steps[index];row.status='completed';row.native_observation=check
    row.artifacts_complete=true;row.artifacts=h.array({});row.manifest={}
  end
  table.insert(report.resumptions,{before=archive,previous_owner=report.owner,owner=host.workspace_owner(),
    first_pending=spec.steps[first] and spec.steps[first].id or nil,
    budget_before=host.budget_status(),budget_scope='new_parent_invocation'})
  report.owner=host.workspace_owner();report.status='running';report.stopped_at=nil
  report.resume_count=#report.resumptions;report.budget_scope='per_owner_invocation'
  host.write(report_path,h.encode(report))
  return execute_pipeline(spec,sources,ctx,report,first)
end

-- Web Save and queue is an explicit execution request. The daemon supplies
-- hash-checked snapshot bytes; no parent model turn has to reinterpret it.
function h.start_pipeline_job(source_path,source,queued_bindings)
  h.subagent_count=0
  local state=h.load_state()
  state.completed=false
  h.emit(state,{type='pipeline_start',specification=source_path})
  local result=h.run_pipeline(h.decode(source),{state=state,depth=0},source_path,nil,queued_bindings)
  local summary=h.encode({kind='native_pipeline_start_job_v1',report=result.run..'/report.json',
    status=result.status,stopped_at=result.stopped_at})
  table.insert(state.messages,{role='assistant',content=summary})
  state.completed=result.status=='completed'
  h.save(state)
  h.emit(state,{type='pipeline_start_result',report=result.run..'/report.json',status=result.status})
  return summary
end

-- A typed queue continuation executes parent Lua directly. Only pending children
-- use inference; no fresh parent prompt can accidentally replay the original job.
function h.resume_pipeline_job(report_path)
  h.subagent_count=0
  local state=h.load_state()
  state.completed=false
  h.emit(state,{type='pipeline_resume_start',report=report_path})
  local result=h.resume_pipeline(report_path,{state=state,depth=0})
  local summary=h.encode({kind='native_pipeline_resume_job_v1',report=report_path,status=result.status,
    reason=result.reason,resume_count=result.resume_count})
  table.insert(state.messages,{role='assistant',content=summary})
  state.completed=result.status=='completed'
  h.save(state)
  h.emit(state,{type='pipeline_resume_result',report=report_path,status=result.status,reason=result.reason})
  return summary
end

h.tool{name='resume_pipeline',description='Continue only the pending tail of a recorded native pipeline after a different previous owner has released the workspace. Requires verified completed artifacts, unchanged inputs/sources, fresh read-back of declared S3/Drive external effects, and matching executable/native policy. Preserves completed rows, saves the exact pre-resume report, uses this parent invocation budget, and records each resumption separately (max 8). Unknown, failed, changed, foreign and legacy-unverifiable work is returned blocked without replay or human approval wait.',
  parameters=h.object({report={type='string',maxLength=512}},{'report'}),
  run=function(a,ctx) return h.resume_pipeline(a.report,ctx) end}

h.tool{name='reconcile_pipeline',description='Read a recorded native pipeline and recheck completed-step artifact bytes against their declared paths and SHA-256 receipts. Returns verified prefix, pending steps, recorded failures and unknown interrupted outcomes. Does not rewrite reports, invoke models/children, verify remote effects, infer process liveness or replay work. Workspace records are not tamper-proof attestations. Available in read-only mode.',
  parameters=h.object({report={type='string',maxLength=512}},{'report'}),
  run=function(a) return h.reconcile_pipeline(a.report) end}

if host.has_secret_broker then
  h.tool{name='verify_remote_sha256',description='Read one registered HTTPS object with the parent secret broker and compare its bytes to an expected SHA-256. Returns HTTP status, byte count, actual digest and verified boolean; never saves or returns the body. GET only, without automatic login or retry. Authenticate explicitly first for actions that require a cached OAuth token. A failed or unknown read does not prove a remote write failed.',
    parameters=h.object({action={type='string',maxLength=128},url={type='string',maxLength=2048},
      expected_sha256={type='string',minLength=64,maxLength=64},
      headers={type='object',additionalProperties={type='string'}},client_cert={type='string',maxLength=128}},
      {'action','url','expected_sha256'}),
    run=function(a)
      local request={operation='read_back',action=a.action,url=a.url,expected_sha256=a.expected_sha256,
        headers=a.headers,client_cert=a.client_cert}
      local result=host.exec({'hrns-broker',h.encode(request)},60)
      if result.exit_code~=0 or result.truncated then
        return {error=result.truncated and 'broker response exceeds output limit' or result.stderr,
          timed_out=result.timed_out,truncated=result.truncated,outcome_unknown=result.outcome_unknown}
      end
      return result.stdout
    end}
end

local images=type(h.config.docker)=='table' and h.config.docker.images or h.array({})
h.tool{name='run_pipeline',description='Run an ordered native pipeline from a JSON specification. Each step gets selected Lua plugin files, preset, granted model, memory/limits, and declared input files. Dependency outputs are checked by SHA-256; optional declared S3/Drive external effects require parent read-back before the suffix starts. A native_effect s3_create step performs one parent-owned conditional PUT with one input and no child/plugins/outputs; restart recovery requires fresh operation-bound read-back and never replays the PUT. An optional parent-configured image enables native Docker commands in /workspace, with no network and fresh /tmp per command. Stops on failed/partial/unknown child or missing outputs; records pending steps without replay. When a failed step needs a Lua repair, repair_pipeline_step can train on its saved source/report without replaying this pipeline; inspect training effects separately, and verify failed-step effects before redeployment. See native pipeline schema in the recipe book. Available models: '..h.encode(h.config.elastic.models)..'. Configured Docker image IDs: '..h.encode(images)..'.',
  parameters=h.object({specification={type='string',maxLength=512}},{'specification'}),
  run=function(a,ctx) return h.run_pipeline(h.decode(host.read(a.specification)),ctx,a.specification) end}

if host.queue_pipeline then
  h.tool{name='queue_pipeline',description='Validate a saved pipeline specification, freeze a hash-pinned snapshot and submit it to the connected always-on parent. The queued job runs after this foreground turn releases the workspace. External input and plugin receipts are pinned at submission and checked during execution; keep those files available. Returns job id and snapshot; inspect /jobs for the final outcome. No human approval wait.',
    parameters=h.object({specification={type='string',maxLength=512},id={type='string',maxLength=40}},{'specification'}),
    run=function(a) return host.queue_pipeline(a.specification,a.id) end}
end
if host.queue_pipeline_resume then
  h.tool{name='queue_pipeline_resume',description='Recheck declared external effects in a saved native pipeline report and queue only its verified pending suffix. The report bytes are hash-pinned at submission and checked again before the parent runs. An unresolved or changed effect stays blocked; this does not replay completed children. Returns the queued job ID for inspection. No human approval wait.',
    parameters=h.object({report={type='string',maxLength=512},id={type='string',maxLength=40}},{'report'}),
    run=function(a) return host.queue_pipeline_resume(a.report,a.id) end}
end
if host.queue_repaired_pipeline then
  h.tool{name='queue_repaired_pipeline',
    description='After inspecting the failed step and accounting for its external effects, submit the latest repair plan recorded by a native parent queue job. The source job must have a verified plan receipt; its saved SHA-256, not current file bytes, pins the new pipeline. The new job keeps its repair origin and runs after this foreground turn releases the workspace. This does not verify unknown external effects or automatically approve a replay. Returns the new job ID; inspect its final result.',
    parameters=h.object({source_job={type='string',maxLength=40},id={type='string',maxLength=40}},{'source_job'}),
    run=function(a) return host.queue_repaired_pipeline(a.source_job,a.id) end}
end
if host.queue_job then
  h.tool{name='queue_job',description='Submit a bounded general task to the connected always-on native parent. Optional delay_seconds schedules it for 1 second to 30 days later; the TUI resumes after its terminal result. Without a delay it runs after this foreground turn releases the workspace. Returns a durable job ID. For a dependent sequence such as run, inspect, repair and redeploy, keep those steps in one general parent job so its run paths share one session; queue_pipeline is for a standalone pipeline. List existing workspace inputs in inputs to pin their SHA-256 before the job starts. Files only named in the prompt are read later and are not pinned. The parent applies its own model, tool and resource limits. Inspect the recorded result before claiming success. No human approval wait or automatic effect replay.',
    parameters=h.object({prompt={type='string',minLength=1,maxLength=16384},id={type='string',maxLength=40},inputs={type='array',items={type='string',maxLength=512},maxItems=64},delay_seconds={type='integer',minimum=1,maximum=2592000}},{'prompt'}),
    run=function(a,ctx)
      local result=host.queue_job(a.prompt,a.id,a.inputs or h.array({}),a.delay_seconds)
      if type(result)=='table' and result.status=='queued' and type(result.id)=='string' then
        ctx.state.queue_yield_id=result.id
      end
      return result
    end}
end
if host.queue_job_result then
  h.tool{name='queue_job_result',description='Read the recorded status and result for a job from the connected native parent. A returned queue job can still have a failed or partial pipeline outcome. Running work is reported unknown if the owner is absent; do not infer success or replay effects. Use the reported pipeline report path for further inspection.',
    parameters=h.object({id={type='string',maxLength=40}},{'id'}),
    run=function(a) return host.queue_job_result(a.id) end}
end
