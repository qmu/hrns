-- Trusted, one-shot tool adapter. No model loop or inference authority.
local h=hrns
local allowed={list=true,read=true,write=true,edit=true,search=true,exec=true,result_read=true}
function h.run(prompt)
  local request=h.decode(prompt)
  if request.operation=="list" then
    local tools=h.array({})
    for _,schema in ipairs(h.schemas(allowed)) do
      local tool=schema["function"]
      table.insert(tools,{name=tool.name,description=tool.description,inputSchema=tool.parameters,
        annotations={readOnlyHint=tool.name=="list" or tool.name=="read" or tool.name=="search" or tool.name=="result_read",
          openWorldHint=false}})
    end
    return h.encode({tools=tools})
  end
  assert(request.operation=="call" and allowed[request.name],"unsupported tool operation")
  assert(type(request.sequence)=="string" and request.sequence:match("^[a-f0-9]+$") and #request.sequence==32,"invalid tool sequence")
  local state={id="mcp-"..request.sequence,tool_sequence=1,depth=0}
  local text,failed=h.execute({id=request.sequence,type="function",["function"]={name=request.name,
    arguments=h.encode(request.arguments)}},state,allowed)
  return h.encode({content=h.array({{type="text",text=text}}),isError=failed})
end
