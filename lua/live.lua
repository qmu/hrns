-- Private controller. Candidate environments never receive this table or loader.
local host, root, copy, compile, limited, stamp, policy_copy = ...
local active, previous, failure
local depth, epoch = 0, 0
local base_revision = host.harness_revision
local exports = { return_tools=true, inspection_feedback=true, work_progress_feedback=true, skill_context=true, memory_context=true }
local pure = { array=true, encode=true, decode=true, truncate=true, object=true, fit=true, fit_pair=true, utf8_prefix=true }
local helpers = { save=true, emit=true, system_prompt=true, new_state=true, schemas=true,
  model=true, compact=true, agent=true, delegate=true, check_candidate=true,
  candidate_status=true, candidate_source=true, preview=true, activate_candidate=true, rollback_candidate=true, live_status=true }
local protected = {version=true,id=true,depth=true,messages=true,system=true,project_instructions=true,task_prompt=true,harness_revision=true}
local controller = {}
assert(getmetatable(root)==nil and getmetatable(root.tools)==nil and getmetatable(root.hooks)==nil,'live controller requires plain baseline registries')
-- Reserve export keys before staging; publication only replaces existing values.
for name in pairs(exports) do if root[name]==nil then root[name]=false end end

local function replace(target, source, keep)
  for key in pairs(target) do if not (keep and keep[key]) then target[key]=nil end end
  for key,value in pairs(source) do if not (keep and keep[key]) then target[key]=value end end
end
local function reject(message) error(message, 0) end
local function failed(value) failure=root.truncate(tostring(value),512);return failure end
local function call(slot, fn, ...)
  assert(active==slot and not failure, 'live version suspended or stale')
  assert(depth<8,'live callback depth exhausted')
  local args=table.pack(...)
  local was_enabled=slot.enabled
  slot.enabled=true;depth=depth+1
  local ok,value=pcall(fn,table.unpack(args,1,args.n))
  depth=depth-1;slot.enabled=was_enabled
  if not ok then error(failed(value),0) end
  if failure then error(failure,0) end
  return value
end

local function stage(id, source, old)
  return limited(function()
    local slot={id=id,enabled=false,denied=false,initializing=true,tools={},hooks={},exports={}}
    local api={api_version=1,config=copy(host.config,65536),policy=policy_copy(),tools={},hooks={},live_state={}}
    slot.api=api
    local function forward(fn, is_pure)
      return function(...)
        if not slot.enabled and not is_pure then slot.denied=true;reject('host actions are forbidden during live initialization/migration') end
        if slot.enabled and failure and not is_pure then reject('live version suspended until rollback') end
        local results=table.pack(fn(...))
        for i=1,results.n do
          if type(results[i])=='table' then results[i]=copy(results[i],2097152) end
        end
        return table.unpack(results,1,results.n)
      end
    end
    for name in pairs(pure) do api[name]=forward(assert(root[name]),true) end
    for name in pairs(helpers) do if root[name] then api[name]=forward(root[name],false) end end
    api.tool=function(spec)
      assert(slot.initializing,'register live tools only during initialization')
      assert(type(spec)=='table' and type(spec.name)=='string' and #spec.name<=64
        and spec.name:match('^[%w_-]+$') and not api.tools[spec.name],'invalid/duplicate live tool')
      assert(type(spec.description)=='string' and #spec.description<=4096 and type(spec.run)=='function','invalid live tool')
      assert(type(spec.parameters)=='table' and spec.parameters.type=='object','live object schema required')
      assert(spec.finish_bookkeeping==nil or type(spec.finish_bookkeeping)=='boolean','invalid live bookkeeping')
      api.tools[spec.name]=spec
    end
    -- The first instruction is append-only; a live module cannot extend it.
    api.prompt=function() end
    api.on=function(event, fn)
      assert(slot.initializing,'register live hooks only during initialization')
      assert(type(event)=='string' and #event<=64 and event:match('^[%w_-]+$') and type(fn)=='function','invalid live hook')
      api.hooks[event]=api.hooks[event] or {};table.insert(api.hooks[event],fn)
    end
    local seed={};for name,value in pairs(api) do if type(value)=='function' then seed[name]=value end end
    local local_host={}
    for name,value in pairs(host) do
      if name~='live_boundary' and name~='live_batch_begin' and name~='live_batch_end' and name~='_policy_view' then
        if type(value)=='function' then local_host[name]=forward(value,name=='json_encode' or name=='json_decode' or name=='array' or name=='check')
        elseif type(value)=='table' then local_host[name]=copy(value,65536)
        else local_host[name]=value end
      end
    end
    slot.host=local_host
    local env={hrns=api,host=local_host,_VERSION=_VERSION}
    for _,name in ipairs({'assert','error','ipairs','next','pairs','pcall','rawequal','select','tonumber','tostring','type','xpcall'}) do env[name]=_G[name] end
    for _,name in ipairs({'table','string','math','utf8'}) do
      env[name]={};for key,value in pairs(_G[name]) do env[name][key]=value end
    end
    env.math.random=forward(math.random,false);env.math.randomseed=forward(math.randomseed,false)
    env._G=env
    compile(source,env)
    assert(env.hrns==api and env.host==local_host,'live module replaced its API/host bindings')
    assert(api.api_version==1 and type(api.tools)=='table' and type(api.hooks)=='table','incompatible live API')
    for name,value in pairs(seed) do assert(api[name]==value,'live module replaced a core helper: '..name) end
    for name,value in pairs(api) do
      if type(value)=='function' then assert(seed[name] or exports[name] or name=='migrate','unsupported live policy export: '..name) end
    end
    assert(not slot.denied,'live initializer attempted a forbidden action')
    local count,metadata=0,0
    for name,spec in pairs(api.tools) do
      assert(type(name)=='string' and #name<=64 and name:match('^[%w_-]+$') and name==spec.name and type(spec.run)=='function','invalid live tool registration')
      assert(type(spec.description)=='string' and #spec.description<=4096 and type(spec.parameters)=='table'
        and spec.parameters.type=='object' and (spec.finish_bookkeeping==nil or type(spec.finish_bookkeeping)=='boolean'),'invalid live tool metadata')
      count=count+1;assert(count<=32,'live tool count exhausted')
      local meta=copy({name=name,description=spec.description,parameters=spec.parameters,finish_bookkeeping=spec.finish_bookkeeping},16384)
      metadata=metadata+#root.encode(meta);assert(metadata<=65536,'live tool metadata budget exhausted')
      slot.tools[name]={meta=meta,fn=spec.run}
    end
    count=0
    for event,functions in pairs(api.hooks) do
      assert(type(event)=='string' and #event<=64 and event:match('^[%w_-]+$') and type(functions)=='table','invalid live hook registry')
      slot.hooks[event]={}
      for _,fn in ipairs(functions) do
        assert(type(fn)=='function','invalid live hook function')
        count=count+1;assert(count<=32,'live hook count exhausted');table.insert(slot.hooks[event],fn)
      end
    end
    for name in pairs(exports) do if api[name]~=nil then assert(type(api[name])=='function','invalid live policy export');slot.exports[name]=api[name] end end
    local state=api.live_state
    if old then
      local saved=copy(old.api.live_state,8192)
      if api.migrate then
        assert(type(api.migrate)=='function','invalid live migration')
        state=api.migrate(saved,{previous=old.id,current=id,api_version=1})
      else state=saved end
    end
    assert(type(state)=='table','live state must be a JSON table')
    api.live_state=copy(state,8192)
    assert(not slot.denied,'live migration attempted a forbidden action')
    slot.initializing=false
    return slot
  end)
end

local function tool_wrapper(slot, entry)
  return function(arguments, context)
    local ok,result=pcall(function()
      local state=copy(context.state,2097152)
      local finished
      local ctx={state=state,depth=context.depth,finish=function(text)
        assert(type(text)=='string' and #text<=4096 and not finished,'invalid live completion')
        finished=text
      end}
      local before=root.encode(stamp())
      local value=call(slot,entry.fn,copy(arguments,2097152),ctx)
      value=copy(value,2097152)
      copy(slot.api.live_state,8192)
      if entry.meta.finish_bookkeeping then assert(root.encode(stamp())==before,'live bookkeeping performed workspace/model actions') end
      if finished then context.finish(finished) end
      replace(context.state,state,protected)
      return value
    end)
    if not ok then error(failed(result),0) end
    return result
  end
end

local function hook_wrapper(slot, fn, event)
  return function(...)
    local originals=table.pack(...)
    local ok,value=pcall(function()
      local args={}
      for i=1,originals.n do args[i]=copy(originals[i],2097152) end
      local result=call(slot,fn,table.unpack(args,1,originals.n))
      result=copy(result,2097152);copy(slot.api.live_state,8192)
      if event=='before_finish' then assert(result==nil or (type(result)=='string' and #result<=4096),'invalid live finish feedback') end
      if event=='before_tool' then assert(result==nil or type(result)=='boolean'
        or (type(result)=='string' and #result<=4096),'invalid live permission feedback') end
      if event=='policy:skill_context' or event=='policy:memory_context' then assert(type(result)=='string','live context export must return text') end
      for i=1,originals.n do if type(originals[i])=='table' then
        local is_state=(event=='before_finish' and i==1) or (event~='before_finish' and i==2)
        if event=='before_tool' and i==1 and type(originals[i].arguments)=='table' then
          replace(originals[i].arguments,args[i].arguments)
        elseif i<=2 then replace(originals[i],args[i],is_state and protected or nil) end
      end end
      return result
    end)
    if not ok then
      failed(value)
      if event=='before_finish' then return 'Live extension failed; a rollback is pending. Observe the version notice before finishing.' end
      if event=='before_tool' then return false end
      return nil
    end
    return value
  end
end

local function registrations(slot)
  local tools,hooks,policies={},{},{}
  for name,value in pairs(root.tools) do if not (active and active.tools[name]) then tools[name]=value end end
  for event,functions in pairs(root.hooks) do
    hooks[event]={}
    for _,fn in ipairs(functions) do if not (active and active.owned_hooks[fn]) then table.insert(hooks[event],fn) end end
  end
  if slot then
    slot.owned_hooks={}
    for name,entry in pairs(slot.tools) do
      assert(not tools[name],'live tool collides with baseline: '..name)
      local meta=copy(entry.meta,16384);meta.run=tool_wrapper(slot,entry);meta.explicit=true;tools[name]=meta
    end
    for event,functions in pairs(slot.hooks) do
      hooks[event]=hooks[event] or {}
      for _,fn in ipairs(functions) do
        local wrapped=hook_wrapper(slot,fn,event);slot.owned_hooks[wrapped]=true;table.insert(hooks[event],wrapped)
      end
    end
    for name,fn in pairs(slot.exports) do
      assert(root[name]==nil or root[name]==false or (active and active.exports[name]),'live export collides with baseline: '..name)
      policies[name]=hook_wrapper(slot,fn,'policy:'..name)
    end
  end
  local schemas=root.array({})
  for name,tool in pairs(tools) do table.insert(schemas,{type='function',['function']={name=name,description=tool.description,parameters=tool.parameters}}) end
  assert(#root.encode(schemas)<=60*1024,'live schemas exceed shared provider envelope')
  return tools,hooks,policies
end

local function commit(slot)
  local tools,hooks,policies=registrations(slot)
  if active then for name in pairs(active.exports) do root[name]=false end end
  root.tools=tools;root.hooks=hooks
  for name,fn in pairs(policies) do root[name]=fn end
  active=slot;failure=nil
end

function controller.initialize(source)
  commit(stage('initial',source,nil))
  host.harness_revision=base_revision..'/live-initial'
  active.host.harness_revision=host.harness_revision
end
function controller.busy() return depth>0 end
function controller.status()
  local valid,value=true,nil
  if active then valid,value=pcall(copy,active.api.live_state,8192) end
  return {active=active and active.id or 'none',previous=previous and previous.id or nil,epoch=epoch,
    failure_pending=failure~=nil,state_valid=valid,state_bytes=active and valid and #root.encode(value) or 0}
end
function controller.boundary(state, action)
  assert(depth==0,'live change during callback')
  local from=active and active.id or 'none'
  local reason
  if failure then
    reason='automatic rollback: '..root.truncate(failure,256)
    local restore=previous;previous=nil;commit(restore)
  elseif action then
    if action.kind=='rollback' then
      assert(previous,'no previous live version')
      local restore=previous;previous=nil;commit(restore);reason='requested rollback'
    else
      local ok,slot=pcall(stage,action.id,action.source,active)
      if ok then
        local old=active
        ok,slot=pcall(function() commit(slot);return active end)
        if ok then previous=old;reason='validated activation' end
      end
      if not ok then reason='activation rejected: '..root.truncate(tostring(slot),256) end
    end
  end
  if not reason then return false end
  epoch=epoch+1
  local current=active and active.id or 'none'
  host.harness_revision=base_revision..'/live-'..epoch..'/'..current
  if active then active.host.harness_revision=host.harness_revision end
  state.harness_revision=host.harness_revision
  table.insert(state.messages,{role='system',content='Live harness change: '..from..' -> '..current..'. '..reason
    ..'. Consult current tool schemas and policy. Original task, selected memory, observed effects and remaining budgets are retained.'})
  host.event(state.id,{type='live_changed',previous=from,current=current,reason=reason,revision=host.harness_revision})
  return true
end

if root.policy.live_model_tools then
  root.tool{name='activate_candidate',description='Queue an independently validated candidate for the next completed tool-batch boundary. Initialization/migration failure keeps the current version. Observe the version notice before finishing.',
    parameters=root.object({id={type='string',maxLength=64}},{'id'}),run=function(a)return root.activate_candidate(a.id)end}
  root.tool{name='rollback_candidate',description='Queue restoration of the previous live module, without undoing observed file/command effects.',
    parameters=root.object({}),run=function()return root.rollback_candidate()end}
  root.tool{name='live_status',description='Inspect the active live-module revision, previous version and change allowance.',
    parameters=root.object({}),run=function()return root.live_status()end}
end
return controller
