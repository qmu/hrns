-- F8: score every candidate against every criterion (LLM as judge), then rank. Candidates come from files.
-- args: {dir = "candidates", criteria = {"correctness", "clarity"}}
return {
  roles = {
    score = function(job)
      local verdict = model.json {
        system = "Score the text for " .. job.criterion .. " from 1 to 10. Reply with JSON {\"score\": n, \"reason\": \"...\"}.",
        prompt = fs.read(job.path), max_tokens = 200,
      }
      return { path = job.path, criterion = job.criterion, score = tonumber(verdict.score) or 0 }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, entry in ipairs(fs.list(args.dir)) do
      if not entry.dir then
        for _, criterion in ipairs(args.criteria) do jobs[#jobs + 1] = { role = "score", path = entry.path, criterion = criterion } end
      end
    end
    local totals = {}
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok then totals[result.output.path] = (totals[result.output.path] or 0) + result.output.score end
    end
    local ranking = {}
    for path, total in pairs(totals) do ranking[#ranking + 1] = { path = path, total = total } end
    table.sort(ranking, function(a, b) return a.total > b.total or (a.total == b.total and a.path < b.path) end)
    return { ranking = ranking }
  end,
}
