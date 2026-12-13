-- C9: a staged pipeline with roles: extract facts from each document, verify each fact against its source, and merge.
-- Every stage is a fan.map whose width is what the previous stage produced; facts that fail verification go to an
-- agent when --allow-agents is given, otherwise they are reported.
-- args: {dir = "reports", agents = false}
return {
  roles = {
    extract = function(job)
      local reply = model.json { system = "List the factual claims as JSON {\"facts\": [\"...\"]}.", prompt = fs.read(job.path), max_tokens = 1500 }
      return { path = job.path, facts = reply.facts or {} }
    end,
    verify = function(job)
      local reply = model.json { system = "Is the claim supported by the text? JSON {\"supported\": true|false}.",
        prompt = "Claim: " .. job.fact .. "\n\nText:\n" .. fs.read(job.path), max_tokens = 100 }
      return { path = job.path, fact = job.fact, supported = reply.supported ~= false }
    end,
    investigate = function(job)
      local done = agent.run { dir = ".", objective = "Check whether this claim from " .. job.path .. " holds, using the files here: " .. job.fact }
      return { fact = job.fact, answer = done.answer }
    end,
  },
  run = function(args)
    local docs = {}
    for _, entry in ipairs(fs.list(args.dir)) do if not entry.dir then docs[#docs + 1] = { role = "extract", path = entry.path } end end
    local checks = {}
    for _, result in ipairs(fan.map(docs)) do
      for _, fact in ipairs(result.ok and result.output.facts or {}) do
        checks[#checks + 1] = { role = "verify", path = result.output.path, fact = tostring(fact) }
      end
    end
    local unsupported = {}
    if #checks > 0 then
      for _, result in ipairs(fan.map(checks)) do
        if result.ok and not result.output.supported then unsupported[#unsupported + 1] = { role = "investigate", path = result.output.path, fact = result.output.fact } end
      end
    end
    if args.agents and #unsupported > 0 then fan.map(unsupported) end
    fs.write("facts-report.json", json.encode({ documents = #docs, facts = #checks, unsupported = #unsupported }))
    return { documents = #docs, facts = #checks, unsupported = #unsupported }
  end,
}
