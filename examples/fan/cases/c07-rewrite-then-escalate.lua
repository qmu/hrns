-- C7: a large mechanical migration. Each file is rewritten by one model call and written back; the model may decline
-- a file it cannot rewrite safely, and only those go to a full agent.
-- args: {dir = "src", suffix = "%.js$", rule = "Replace var with let or const."}
return {
  roles = {
    rewrite = function(job)
      local reply = model.json {
        system = "Apply the rule to the file. Reply with JSON {\"safe\": true, \"text\": \"<whole new file>\"} or "
          .. "{\"safe\": false, \"why\": \"...\"} when the change needs more than this file.",
        prompt = "Rule: " .. job.rule .. "\n\nFile " .. job.path .. ":\n" .. fs.read(job.path), max_tokens = 8000,
      }
      if reply.safe == true and type(reply.text) == "string" then fs.write(job.path, reply.text); return { path = job.path, done = true } end
      return { path = job.path, done = false, why = reply.why }
    end,
    escalate = function(job)
      local done = agent.run { dir = job.path:match("^(.*)/[^/]+$") or ".", objective = "Apply this rule to "
        .. job.path:match("[^/]+$") .. " and whatever it touches, keeping behaviour: " .. job.rule .. "\nWhy it was not mechanical: " .. tostring(job.why) }
      return { path = job.path, exit_code = done.exit_code }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, entry in ipairs(fs.list(args.dir, { recursive = true })) do
      if not entry.dir and entry.path:match(args.suffix) then jobs[#jobs + 1] = { role = "rewrite", path = entry.path, rule = args.rule } end
    end
    local hard, rewritten = {}, 0
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok and result.output.done then rewritten = rewritten + 1
      elseif result.ok then hard[#hard + 1] = { role = "escalate", path = result.output.path, why = result.output.why, rule = args.rule } end
    end
    if #hard > 0 then fan.map(hard) end
    return { files = #jobs, rewritten = rewritten, escalated = #hard }
  end,
}
