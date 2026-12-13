-- Probe worker for eval/test_native_fan_dynamic.py: each role exercises one host operation or fan-out shape.
local retried = false
return {
  roles = {
    leaf = function(job) return { n = job.n } end,
    chain = function(job)
      if job.depth == 0 then return { depth = 0 } end
      local below = fan.map({ { role = "chain", depth = job.depth - 1 } })
      return { depth = below[1].output.depth + 1 }
    end,
    read = function(job) return { text = fs.read(job.path) } end,
    list = function(job) return { entries = fs.list(job.path or ".", { recursive = job.recursive }) } end,
    write = function(job) return { bytes = fs.write(job.path, job.text) } end,
    exec = function(job) return proc.run(job.argv) end,
    agent = function(job) return agent.run { dir = job.dir, objective = "say hi" } end,
    http = function(job) return { status = http.get(job.url).status } end,
    model = function(job) return { text = model.complete { prompt = job.prompt or "x" } } end,
    retry = function(job)
      local results = fan.map({ { role = "leaf", n = 1 }, { role = "leaf", n = 2 } })
      if not retried then retried = true; error("fail once after fan.map", 0) end
      return { leaves = #results }
    end,
    spawn = function(job)
      local ids = fan.spawn({ { role = "leaf", n = 1 }, { role = "leaf", n = 2 }, { role = "leaf", n = 3 } })
      return { ids = ids }
    end,
    many = function(job)
      local jobs = {}
      for n = 1, job.count do jobs[n] = { role = "leaf", n = n } end
      local total = 0
      for _, result in ipairs(fan.map(jobs)) do total = total + result.output.n end
      return { total = total }
    end,
  },
  run = function(job) return { plain = true } end,
}
