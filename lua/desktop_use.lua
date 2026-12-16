local h = hrns
if not host.operate_desktop or host.task_mode then return end

h.on("before_request", function(request, state)
  if (state.depth or 0) == 0 then return end
  for i = #(request.tools or {}), 1, -1 do
    if request.tools[i]["function"].name == "operate_desktop" then table.remove(request.tools, i) end
  end
end)

h.tool {
  name = "operate_desktop",
  description = "Inspect one running macOS app by bundle ID or exact name. The decision model receives its window image and controls. The main model may receive control labels. Default dry-run previews one action. Use background only for requested changes. Results are unverified.",
  parameters = h.object({
    goal = {type="string",maxLength=4096},
    target_app = {type="string",maxLength=256},
    mode = {type="string",enum={"dry-run","background"}},
    max_steps = {type="integer",minimum=1,maximum=60},
  }, {"goal","target_app"}),
  run = function(a, ctx)
    assert((ctx.depth or 0) == 0, "desktop use requires a parent session")
    return host.operate_desktop(h.encode(a))
  end,
}
