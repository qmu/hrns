-- Parent policy only. This plan grants no authority: the deployment host must
-- enforce its capabilities, budgets and resource ceilings independently.
local levels = {
  { name = "M0", context = 24576, calls = 6, mib = 4 },
  { name = "M1", context = 49152, calls = 12, mib = 6 },
  { name = "M2", context = 98304, calls = 24, mib = 8 },
  { name = "M3", context = 196608, calls = 48, mib = 10 },
}
local purposes = {
  triage = { write = false, exec = false },
  review = { write = false, exec = true },
  fix = { write = true, exec = true },
  feature = { write = true, exec = true },
}
local fleet = {}
local function integer(value, low, high, name)
  assert(type(value) == "number" and value == math.floor(value)
    and value >= low and value <= high, name .. " is outside its integer bounds")
  return value
end

function fleet.plan(target, purpose, clones, working_set_kib)
  assert(type(target) == "table", "target must be an object")
  local authority = purposes[purpose]
  assert(authority, "unknown fleet purpose")
  clones = integer(clones == nil and 1 or clones, 1, 64, "clones")
  local available = integer(target.mem_available_mib, 0, 2147483647, "mem_available_mib")
  local reserve = integer(target.reserve_mib == nil and 64 or target.reserve_mib, 0, 2147483647, "reserve_mib")
  assert(target.exec == nil or type(target.exec) == "boolean", "target.exec must be boolean")
  if working_set_kib ~= nil then
    integer(working_set_kib, 1, 2147483647, "working_set_kib")
  end
  local selected
  for _, level in ipairs(levels) do
    if clones * level.mib <= available - reserve then
      selected = level
      if working_set_kib and level.context >= 2 * working_set_kib * 1024 then break end
    end
  end
  assert(selected, "target cannot hold that many clones at the smallest level")
  -- Fresh tables: callers cannot mutate future planning policy.
  local plugins = {}
  if authority.write then plugins = { "append_writer", "budget_finisher" } end
  if hrns then plugins = hrns.array(plugins) end
  return {
    purpose = purpose, clones = clones,
    preset = purpose == "triage" and selected.name == "M0" and "minimum" or "standard",
    level = selected.name,
    limits = { context_bytes = selected.context, tool_output_bytes = 4096,
      max_tool_calls = selected.calls, resource_level = 0 },
    capabilities = { write = authority.write, exec = authority.exec and target.exec == true },
    plugins = plugins, memory_budget_mib = clones * selected.mib,
  }
end

if hrns then
  -- A deployment explicitly selects source snapshots and a preset for this child.
  -- Suggested recipe names in the resource plan are not source deployment.
  function fleet.delegate(envelope, target, purpose, working_set_kib, scope, deployment)
    assert(hrns.delegate, "process delegation unavailable")
    local plan = fleet.plan(target, purpose, 1, working_set_kib)
    local task = hrns.decode(hrns.encode(envelope))
    assert(type(task) == "table", "task envelope required")
    assert(task.capabilities == nil or type(task.capabilities) == 'table', 'capabilities must be an object')
    task.capabilities = task.capabilities or {}
    for _, key in ipairs({'write', 'exec'}) do
      local requested = task.capabilities[key]
      assert(requested == nil or type(requested) == 'boolean', 'capability must be boolean')
      assert(not requested or plan.capabilities[key], 'capability exceeds fleet purpose or target')
    end
    assert(task.limits == nil or type(task.limits) == 'table', 'limits must be an object')
    task.limits = task.limits or {}
    for _, key in ipairs({'context_bytes', 'tool_output_bytes', 'max_tool_calls'}) do
      local requested = task.limits[key]
      if requested ~= nil then integer(requested, 1, 2147483647, key) end
      task.limits[key] = math.min(requested or plan.limits[key], plan.limits[key])
    end
    return hrns.delegate(task, scope, deployment)
  end
  hrns.fleet = fleet
  if hrns.delegate then
    local mapping = hrns.object({from={type='string',maxLength=1024},to={type='string',maxLength=1024}}, {'from','to'})
    hrns.tool {
      name='deploy_harness',
      description='Run one child with up to four saved Lua plugins (16 KiB total). The parent snapshots their sources; the child reads only declared inputs and publishes declared outputs on completion. Optional preset, model, image, remote, memory and budgets remain within parent grants. Image commands need write and exec; SSH uses a configured target: '..table.concat(host.remote_targets or {}, ', ')..'. Returns measured child outcome and source/artifact receipts. Inspect artifacts before claiming quality; no independent certification.',
      parameters=hrns.object({
        objective={type='string',maxLength=16384},
        plugins={type='array',items={type='string',maxLength=1024},maxItems=4},
        preset={type='string',enum=hrns.array({'minimum','standard','full'})},
        model={type='string',maxLength=128},
        image={type='string',maxLength=71},
        remote={type='string',maxLength=128},
        exec={type='boolean'},
        memory={type='array',items={type='string'},maxItems=16},
        inputs={type='array',items=mapping,maxItems=16},
        outputs={type='array',items=mapping,maxItems=16},
        write={type='boolean'},
        max_requests={type='integer',minimum=1,maximum=1000},
        max_total_tokens={type='integer',minimum=1},
      },{'objective','plugins'}),
      run=function(a,ctx)
        assert((ctx.depth or 0)==0, 'research subagents cannot deploy harnesses')
        local sources, bytes = hrns.array({}), 0
        for _,path in ipairs(a.plugins) do
          local source=host.read(path)
          bytes=bytes+#source
          assert(bytes<=16384, 'deployment plugin sources exceed 16 KiB')
          table.insert(sources,source)
        end
        ctx.state.delegation_sequence=(ctx.state.delegation_sequence or 0)+1
        hrns.save(ctx.state)
        return hrns.delegate({version=1,id='harness',invocation_id='harness-'..ctx.state.delegation_sequence,
          objective=a.objective,memory=a.memory or hrns.array({}),
          capabilities={write=a.write or false,exec=a.exec==true or (a.exec==nil and a.image~=nil)},
          limits={max_requests=a.max_requests or hrns.config.max_requests,
            max_total_tokens=a.max_total_tokens or hrns.config.max_total_tokens}},
          {inputs=a.inputs or hrns.array({}),outputs=a.outputs or hrns.array({})},
          {preset=a.preset or 'standard',plugins=sources,model=a.model,image=a.image,remote=a.remote})
      end,
    }
  end
end
return fleet
