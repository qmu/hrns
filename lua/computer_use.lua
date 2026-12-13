local h = hrns
if host.operate_browser and not host.task_mode then
  h.on("before_request", function(request, state)
    if (state.depth or 0) > 0 then
      for i = #(request.tools or {}), 1, -1 do
        if request.tools[i]["function"].name == "operate_browser" then table.remove(request.tools, i) end
      end
    end
  end)
  local text = {type="string"}
  h.tool {
    name="operate_browser",
    description="Operate a fresh browser on the named action's allowed origins. The goal and screenshots go to OpenAI and responses are stored there. Use login_steps for secret placeholders. Results are unverified.",
    parameters=h.object({action=text,goal={type="string",maxLength=8192},start_url=text,
      max_steps={type="integer",minimum=1,maximum=60},
      login_steps={type="array",maxItems=32,items=h.object({op=text,url=text,selector=text,value=text,
        timeout_ms={type="integer"},max_text_chars={type="integer"},save_as=text},{"op"})}},{"action","goal","start_url"}),
    run=function(a,ctx)
      assert((ctx.depth or 0)==0,"computer use requires a parent session")
      return host.operate_browser(h.encode(a))
    end,
  }
end
