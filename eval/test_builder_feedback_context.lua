-- Offline test of the large saved-pipeline feedback path; no product Lua runtime.
hrns={delegate=true,config={docker={},elastic={models={}}},
  decode=function(value) return value end,
  encode=function(value)
    if type(value)~='table' then return tostring(value) end
    local parts={}
    for key,item in pairs(value) do table.insert(parts,tostring(key)..':'..tostring(item)) end
    return table.concat(parts,',')
  end,
  array=function(value) return value or {} end,
  object=function() return {} end,
  tool=function() end,
  truncate=function(value,limit) return value:sub(1,limit) end}
host={text_sha256=function(text) assert(#text==40000);return 'recorded-hash' end}
dofile('lua/builder.lua')
local context
for index=1,20 do
  local name,value=debug.getupvalue(hrns.build_harness,index)
  if name=='revision_feedback_context' then context=value end
end
assert(context)
local receipts={}
for index=1,40 do receipts[index]={ordinal=index,surface='browser'} end
local report={kind='native_pipeline_v1',status='partial',stopped_at='download',
  steps={{id='prepare',status='completed'},
    {id='download',status='failed',error='transport failure',
      executor_receipts=receipts,handoff=string.rep('h',3000)}}}
local compact=context('runs/failed/report.json','{}',report)
assert(compact==report)
local summary=context('runs/failed/report.json',string.rep('x',40000),report)
assert(summary.kind=='bounded_pipeline_revision_context')
assert(summary.raw_bytes==40000 and summary.raw_sha256=='recorded-hash')
assert(summary.full_report_omitted==true and summary.stopped_at=='download')
assert(summary.failed_step.error=='transport failure')
assert(#summary.failed_step.executor_receipts==32)
assert(summary.failed_step.executor_receipts_omitted==8)
assert(#summary.failed_step.handoff==2048)
assert(#summary.steps==2 and summary.steps[1].status=='completed')
assert(not pcall(context,'runs/failed/report.json',string.rep('x',40000),{kind='other',steps={}}))
print('large pipeline revision feedback: ok')
