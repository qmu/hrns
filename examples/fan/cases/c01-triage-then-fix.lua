-- C1: fan first, agents only where needed. Every source file is triaged with one cheap model call; only the files
-- flagged as needing work go to full agents, each in that file's own directory.
-- args: {dir = "src", suffix = "%.rs$", ask = "Does this file contain a TODO that can be completed safely?"}
-- Run with --allow-agents (and --allow-write so agents' reports can be saved).
return {
  roles = {
    triage = function(job)
      local verdict = model.json {
        system = "Answer with JSON {\"needs_work\": true|false, \"why\": \"...\"}.",
        prompt = job.ask .. "\n\nFile " .. job.path .. ":\n" .. fs.read(job.path, { max_bytes = 64 * 1024 }), max_tokens = 200,
      }
      return { path = job.path, needs_work = verdict.needs_work == true, why = verdict.why }
    end,
    fix = function(job)
      local dir = job.path:match("^(.*)/[^/]+$") or "."
      local done = agent.run { dir = dir, objective = "In " .. job.path:match("[^/]+$") .. ": " .. job.ask .. " Do it. Reason found: " .. tostring(job.why) }
      return { path = job.path, exit_code = done.exit_code, answer = done.answer }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, entry in ipairs(fs.list(args.dir, { recursive = true })) do
      if not entry.dir and entry.path:match(args.suffix) then jobs[#jobs + 1] = { role = "triage", path = entry.path, ask = args.ask } end
    end
    local fixes = {}
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok and result.output.needs_work then
        fixes[#fixes + 1] = { role = "fix", path = result.output.path, why = result.output.why, ask = args.ask }
      end
    end
    local fixed = 0
    if #fixes > 0 then
      for _, result in ipairs(fan.map(fixes)) do if result.ok and result.output.exit_code == 0 then fixed = fixed + 1 end end
    end
    return { triaged = #jobs, flagged = #fixes, fixed = fixed }
  end,
}
