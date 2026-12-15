-- Shared Standard/Full routing mechanics. Inactive until trusted parent Lua selects targets.
local h=hrns
local route
local function metadata(tool)
  return h.encode({name=tool.name,description=tool.description,parameters=tool.parameters,
    finish_bookkeeping=tool.finish_bookkeeping or false})
end
local function unchanged(saved)
  local tool=h.tools[saved.tool.name]
  return tool==saved.tool and tool.run==saved.run and metadata(tool)==saved.metadata
end
local function flow_allows(name,state)
  return not h.flow or not h.flow.permits or h.flow.permits(name,state)
end

function h.register_tool_router(spec)
  assert(h.policy.tool_routing and not host.task_mode,'tool routing requires a coding parent')
  assert(not route,'only one immutable tool router per harness')
  assert(type(spec)=='table' and type(spec.targets)=='table' and #spec.targets>=1 and #spec.targets<=128,
    'select 1..128 routing targets')
  for key in pairs(spec) do assert(key=='targets','unsupported router configuration') end
  local targets,names,count={},h.array({}),0
  for index,name in pairs(spec.targets) do
    assert(math.type(index)=='integer' and index>=1 and index<=#spec.targets,'targets must be a dense array')
    local tool=type(name)=='string' and h.tools[name]
    assert(tool and not tool.finish_bookkeeping and name~='tool_call' and name~='tool_lookup'
      and not targets[name],'invalid/duplicate/bookkeeping routing target')
    count=count+1;names[#names+1]=name
    targets[name]={tool=tool,run=tool.run,metadata=metadata(tool)}
  end
  assert(count==#spec.targets,'targets must be a dense array');table.sort(names)
  assert(not h.tools.tool_call and not h.tools.tool_lookup,'routing tool names already registered')
  local function selected(name,state,allowed)
    local saved=assert(targets[name],'target not selected by parent')
    assert((state.depth or 0)==0,'routing is root-only')
    assert(not allowed or allowed[name],'target unavailable to this agent')
    assert(flow_allows(name,state),'target denied by current flow')
    assert(unchanged(saved),'routing target definition changed')
    return saved.tool
  end
  -- Discovery and direct calls share the immutable selection and guards.
  h.route_permits=function(name,state,allowed)
    local ok=pcall(selected,name,state,allowed)
    return ok
  end
  h.tool {name='tool_lookup',description='Read one parent-selected tool schema without executing or enabling it. Prefer directly offered tools; for a latent tool inspect its schema here, then use tool_call. Current permissions still apply.',
    parameters=h.object({name={type='string',enum=names}},{'name'}),
    run=function(a,ctx)
      local tool=selected(a.name,ctx.state,ctx.allowed)
      return {name=tool.name,description=tool.description,parameters=tool.parameters}
    end}
  h.tool {name='tool_call',description='Invoke exactly one parent-selected tool with its normal arguments. Use tool_lookup for latent schemas. Normal validation, policy, host guards and budgets apply. Completion and lifecycle bookkeeping must use their direct tools.',
    parameters=h.object({name={type='string',enum=names},arguments={type='object',properties={},additionalProperties=true}},{'name','arguments'}),
    run=function() error('tool_call requires the shared execution dispatcher',0) end}
  route={targets=targets,selected=selected,proxy={tool=h.tools.tool_call,run=h.tools.tool_call.run,metadata=metadata(h.tools.tool_call)}}
  -- Interpretation only: no permissions are granted and the original protocol call is never mutated.
  h.resolve_tool_call=function(call,decoded)
    if call['function'].name~='tool_call' then return call end
    local a=decoded or h.decode(call['function'].arguments)
    assert(type(a)=='table' and targets[a.name] and a.arguments~=nil,'invalid routed call')
    return {id=call.id,type=call.type,['function']={name=a.name,arguments=h.encode(a.arguments)}}
  end
  h.check_tool_route=function(call,state,allowed)
    assert(unchanged(route.proxy),'router definition changed')
    local a=h.decode(call['function'].arguments)
    assert(flow_allows('tool_call',state),'router denied by current flow')
    selected(a.name,state,allowed)
  end
end
