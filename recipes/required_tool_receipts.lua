-- hrns-plugin: policy
-- Parent-selected operational evidence, not a semantic task grader.
local h=hrns
assert(h.policy.plain_reply_status == "answered",'required tool receipts need a coding agent')
assert(not h.require_tool_receipts,'required tool receipts already loaded')
local registered=false
function h.require_tool_receipts(spec)
  assert(not registered,'register required tool receipts once per harness')
  assert(type(spec)=='table' and #spec>=1 and #spec<=8,'select 1..8 receipt requirements')
  local requirements,ids,pinned={}, {}, {}
  local count=0
  for index,item in pairs(spec) do
    assert(math.type(index)=='integer' and index>=1 and index<=#spec,'requirements must be a dense array')
    assert(type(item)=='table','receipt requirement must be an object')
    for key in pairs(item) do
      assert(key=='id' or key=='label' or key=='tool' or key=='fields' or key=='after_compaction','unknown receipt requirement field')
    end
    assert(type(item.id)=='string' and #item.id>=1 and #item.id<=64 and not ids[item.id],'invalid/duplicate receipt id')
    assert(type(item.label)=='string' and #item.label>=1 and #item.label<=128,'bounded receipt label required')
    local tool=type(item.tool)=='string' and h.tools[item.tool]
    assert(tool and not tool.finish_bookkeeping,'select a registered observation tool')
    assert(item.after_compaction==nil or type(item.after_compaction)=='boolean','after_compaction must be boolean')
    assert(type(item.fields)=='table','expected result fields required')
    local fields,n={},0
    for key,value in pairs(item.fields) do
      assert(type(key)=='string' and #key>=1 and #key<=64,'bounded result field name required')
      assert(type(value)=='boolean' or math.type(value)=='integer' or type(value)=='string' and #value<=256,'expected fields must be bounded scalars')
      fields[key]=value;n=n+1
    end
    assert(n>=1 and n<=8,'select 1..8 expected result fields')
    requirements[#requirements+1]={id=item.id,label=item.label,tool=item.tool,fields=fields,after_compaction=item.after_compaction==true}
    ids[item.id]=true;count=count+1
    pinned[item.tool]={tool=tool,run=tool.run,parameters=h.encode(tool.parameters)}
  end
  assert(count==#spec,'requirements must be a dense array')
  registered=true
  local active -- Invocation-local only; old session receipts never satisfy a new run/resume.
  local function matches_definition(name)
    local saved=pinned[name];local tool=h.tools[name]
    return tool==saved.tool and tool.run==saved.run and h.encode(tool.parameters)==saved.parameters
  end
  local function publish(state)
    state.required_tool_receipts={matched={}}
    for id,value in pairs(active or {}) do if value then state.required_tool_receipts.matched[id]=true end end
  end
  h.on('run_start',function(_,state) if (state.depth or 0)==0 then active={};publish(state) end end)
  h.on('compaction',function(_,state)
    if (state.depth or 0)~=0 then return end
    active=active or {}
    for _,item in ipairs(requirements) do if item.after_compaction then active[item.id]=nil end end
    publish(state)
  end)
  h.on('tool_end',function(event,state)
    if (state.depth or 0)~=0 then return end
    if event.is_error~=false or type(event.result)~='string' or not pinned[event.name] or not matches_definition(event.name) then return end
    local ok,result=pcall(h.decode,event.result)
    if not ok or type(result)~='table' then return end
    active=active or {}
    for _,item in ipairs(requirements) do
      if item.tool==event.name then
        local matched=true
        for key,value in pairs(item.fields) do if result[key]~=value then matched=false;break end end
        if matched then active[item.id]=true end
      end
    end
    publish(state)
  end)
  h.on('before_finish',function(state)
    if (state.depth or 0)~=0 then return end
    if state.finish_status and state.finish_status~='completed' and state.finish_status~='done' then return end
    local missing={}
    for _,item in ipairs(requirements) do
      if not matches_definition(item.tool) and active then active[item.id]=nil end
      if not (active and active[item.id]) then missing[#missing+1]=item.label end
    end
    if #missing>0 then
      publish(state)
      return 'Required tool evidence is still missing: '..table.concat(missing,'; ')
        ..'. Obtain it with permitted tools before claiming completion. If unavailable, report partial/blocked/failed explicitly; do not replay uncertain effects.'
    end
  end)
end
