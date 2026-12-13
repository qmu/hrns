-- Evaluation-only policy for one synthetic file; not a general sandbox.
hrns.on('before_tool',function(call)
  if call.name=='read' and call.arguments.path=='private.txt' then return false end
end)
