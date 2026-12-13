-- C10: crawl and extract with the fan; pages whose extracted facts conflict with the others go to one agent each.
-- args: {urls = {"http://..."}, field = "founding year", agents = true}
return {
  roles = {
    page = function(job)
      local page = http.get(job.url)
      local _, text = html_text(page.body, 8000)
      local reply = model.json { system = "Extract the " .. job.field .. ". JSON {\"value\": \"...\"}.", prompt = text, max_tokens = 100 }
      return { url = job.url, value = tostring(reply.value) }
    end,
    investigate = function(job)
      local done = agent.run { dir = ".", objective = "Sources disagree on the " .. job.field .. ": " .. job.url .. " says "
        .. job.value .. " but most say " .. job.majority .. ". Find out which is right and write findings.md." }
      return { url = job.url, answer = done.answer }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, url in ipairs(args.urls) do jobs[#jobs + 1] = { role = "page", url = url, field = args.field } end
    local results, counts, majority, most = fan.map(jobs), {}, nil, 0
    for _, result in ipairs(results) do
      if result.ok then
        local value = result.output.value
        counts[value] = (counts[value] or 0) + 1
        if counts[value] > most then majority, most = value, counts[value] end
      end
    end
    local odd = {}
    for _, result in ipairs(results) do
      if result.ok and result.output.value ~= majority then
        odd[#odd + 1] = { role = "investigate", url = result.output.url, value = result.output.value, majority = majority, field = args.field }
      end
    end
    if args.agents and #odd > 0 then fan.map(odd) end
    return { pages = #jobs, majority = majority, conflicting = #odd }
  end,
}
