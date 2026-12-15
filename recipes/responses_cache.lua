-- hrns-plugin: adds
-- Optional supported Responses broker path; no history/content/authority changes.
local h = hrns
assert((h.policy.pace_context == "root" or h.policy.pace_context == "all") and not host.task_mode, 'responses_cache needs a Standard or Full parent')
h.on('request_ready',function(request,state)
  if (state.depth or 0)~=0 then return end
  local history={}
  for _,message in ipairs(state.messages) do history[message]=true end
  local selected
  for index,message in ipairs(request.messages or {}) do
    if history[message] and (message.role=='user' or message.role=='tool')
      and type(message.content)=='string' and #message.content>0 then selected=index end
  end
  if not selected then return end -- Auxiliary/projected requests may have no retained text boundary.
  local messages=h.array({})
  for index,message in ipairs(request.messages) do
    if index==selected then
      local copy={}
      for key,value in pairs(message) do copy[key]=value end
      copy._hrns_cache_breakpoint=true
      message=copy
    end
    messages[#messages+1]=message
  end
  request.messages=messages
end)
