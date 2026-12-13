-- C3: run every test package at once, then hand each failing one to a full agent with its output.
-- args: {packages = {"a", "b", "c"}, test = {"cargo", "test", "--quiet"}}
-- Run from the CLI with --allow-exec --allow-agents: the `fan` tool never grants commands to workers.
return {
  roles = {
    test = function(job)
      local ran = proc.run(job.test, { dir = job.dir, timeout_s = 600 })
      return { dir = job.dir, exit_code = ran.exit_code, output = ran.stdout .. ran.stderr }
    end,
    fix = function(job)
      local done = agent.run { dir = job.dir, objective = "The tests in this directory fail. Make them pass without weakening them.\nCommand: "
        .. table.concat(job.test, " ") .. "\nOutput:\n" .. job.output:sub(-6000) }
      local again = proc.run(job.test, { dir = job.dir, timeout_s = 600 })
      return { dir = job.dir, agent_exit = done.exit_code, exit_code = again.exit_code }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, dir in ipairs(args.packages) do jobs[#jobs + 1] = { role = "test", dir = dir, test = args.test } end
    local failing = {}
    for _, result in ipairs(fan.map(jobs)) do
      if result.ok and result.output.exit_code ~= 0 then
        failing[#failing + 1] = { role = "fix", dir = result.output.dir, test = args.test, output = result.output.output }
      end
    end
    local passing_after = 0
    if #failing > 0 then
      for _, result in ipairs(fan.map(failing)) do if result.ok and result.output.exit_code == 0 then passing_after = passing_after + 1 end end
    end
    return { packages = #jobs, failing = #failing, fixed = passing_after }
  end,
}
