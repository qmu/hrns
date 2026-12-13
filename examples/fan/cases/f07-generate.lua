-- F7: generate many distinct test fixtures, one model call each, each written to its own file.
-- args: {count = 200, kind = "customer record", dir = "fixtures"}
return {
  roles = {
    one = function(job)
      local record = model.json {
        system = "Invent one realistic " .. job.kind .. " as a JSON object. Vary it with the seed.",
        prompt = "Seed: " .. job.n, max_tokens = 400,
      }
      local path = string.format("%s/%04d.json", job.dir, job.n)
      fs.write(path, json.encode(record))
      return { path = path }
    end,
  },
  run = function(args)
    local jobs = {}
    for n = 1, args.count do jobs[n] = { role = "one", n = n, kind = args.kind, dir = args.dir } end
    local written = 0
    for _, result in ipairs(fan.map(jobs)) do if result.ok then written = written + 1 end end
    return { written = written }
  end,
}
