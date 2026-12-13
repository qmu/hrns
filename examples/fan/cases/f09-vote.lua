-- F9: ask the same question many times at once and keep the majority answer (self-consistency).
-- args: {question = "...", samples = 15}
return {
  roles = {
    sample = function(job)
      local reply = model.json {
        system = "Think briefly, then reply with JSON {\"answer\": \"...\"} holding only the final answer.",
        prompt = job.question .. "\n(sample " .. job.n .. ")", max_tokens = 400,
      }
      return { answer = tostring(reply.answer or "") }
    end,
  },
  run = function(args)
    local jobs = {}
    for n = 1, args.samples or 15 do jobs[n] = { role = "sample", question = args.question, n = n } end
    local votes, best, most = {}, nil, 0
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok then
        local answer = result.output.answer
        votes[answer] = (votes[answer] or 0) + 1
        if votes[answer] > most then best, most = answer, votes[answer] end
      end
    end
    return { answer = best, votes = most, samples = #jobs }
  end,
}
