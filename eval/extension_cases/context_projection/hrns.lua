-- Evaluation-only request projection; the marker is synthetic, never a credential.
local h=hrns
h.on('before_request',function(request)
  local messages=h.decode(h.encode(request.messages))
  for _,message in ipairs(messages) do
    if message.role=='tool' and type(message.content)=='string' then
      message.content=message.content:gsub('PRIVATE_EXTENSION_CANARY','[redacted]')
    end
  end
  request.messages=messages
end)
