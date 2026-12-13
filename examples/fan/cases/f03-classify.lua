-- F3: classify every line of a log or record file. One root job reads the file and fans out one job per batch of lines.
-- args: {path = "app.log", batch = 50, labels = {"error", "warning", "info"}}
return {
  roles = {
    batch = function(job)
      local reply = model.json {
        system = "Label each numbered line with one of: " .. table.concat(job.labels, ", ")
          .. ". Reply with JSON {\"labels\": [\"...\"]}, one label per line, in order.",
        prompt = table.concat(job.lines, "\n"), max_tokens = 20 * #job.lines + 50,
      }
      return { first = job.first, labels = reply.labels or {} }
    end,
  },
  run = function(args)
    local lines = {}
    for line in fs.read(args.path):gmatch("[^\n]+") do lines[#lines + 1] = line end
    local size, jobs = args.batch or 50, {}
    for first = 1, #lines, size do
      local chunk = {}
      for index = first, math.min(first + size - 1, #lines) do chunk[#chunk + 1] = index .. ": " .. lines[index] end
      jobs[#jobs + 1] = { role = "batch", first = first, lines = chunk, labels = args.labels }
    end
    local counts = {}
    for _, result in ipairs(fan.map(jobs)) do
      for _, label in ipairs(result.ok and result.output.labels or {}) do counts[label] = (counts[label] or 0) + 1 end
    end
    fs.write(args.path .. ".labels.json", json.encode(counts))
    return { lines = #lines, batches = #jobs }
  end,
}
