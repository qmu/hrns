-- C5: generate many ideas at once, score them all at once, then let full agents prototype only the best few.
-- args: {problem = "...", ideas = 40, keep = 3, dir_prefix = "prototypes/"}  (directories prototypes/1.. must exist)
return {
  roles = {
    idea = function(job)
      return model.json { system = "Propose one distinct approach. Reply with JSON {\"title\": \"...\", \"plan\": \"...\"}.",
        prompt = job.problem .. "\n(idea " .. job.n .. ")", max_tokens = 400 }
    end,
    score = function(job)
      local verdict = model.json { system = "Score feasibility times impact from 1 to 100. Reply with JSON {\"score\": n}.",
        prompt = job.problem .. "\n\nApproach: " .. tostring(job.idea.title) .. "\n" .. tostring(job.idea.plan), max_tokens = 100 }
      return { idea = job.idea, score = tonumber(verdict.score) or 0 }
    end,
    prototype = function(job)
      local done = agent.run { dir = job.dir, objective = "Prototype this approach here and report what you learned:\n"
        .. tostring(job.idea.title) .. "\n" .. tostring(job.idea.plan) }
      return { dir = job.dir, exit_code = done.exit_code, answer = done.answer }
    end,
  },
  run = function(args)
    local jobs = {}
    for n = 1, args.ideas do jobs[n] = { role = "idea", problem = args.problem, n = n } end
    local scoring = {}
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok then scoring[#scoring + 1] = { role = "score", problem = args.problem, idea = result.output } end
    end
    local scored = {}
    for _, result in ipairs(fan.map(scoring)) do if result.ok then scored[#scored + 1] = result.output end end
    table.sort(scored, function(a, b) return a.score > b.score end)
    local prototypes = {}
    for n = 1, math.min(args.keep, #scored) do
      prototypes[n] = { role = "prototype", idea = scored[n].idea, dir = (args.dir_prefix or "prototypes/") .. n }
    end
    local done = #prototypes > 0 and fan.map(prototypes) or {}
    return { ideas = #jobs, scored = #scored, prototyped = #done }
  end,
}
