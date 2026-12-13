-- Review every source file under the fan root through several lenses at once.
-- The root job lists the directories, one job per directory lists its files, and one job per file and lens
-- reads the file and asks the model once. Nothing here is fixed in advance: the tree decides the fan-out.
--
--   hrns fan --worker examples/fan/review-tree.lua --root path/to/repo --nodes local:64 --model claude-haiku-5-5 \
--     --out review-1 --allow-write --args '{"lenses":["security","performance"],"suffix":"%.rs$"}'
local LENSES = { "security", "performance" }

return {
  schemas = {
    review = { type = "object", required = { "path", "lens", "issues" } },
  },
  roles = {
    review = function(job)
      local text = fs.read(job.path, { max_bytes = 64 * 1024 })
      local verdict = model.json {
        system = "You review code for " .. job.lens .. " problems only. Reply with JSON: {\"issues\": [\"...\"]}.",
        prompt = "FIXTURE: {\"issues\": []}\nFile: " .. job.path .. "\n\n" .. text,
        max_tokens = 600,
      }
      return { path = job.path, lens = job.lens, issues = verdict.issues or {} }
    end,
    dir = function(job)
      local jobs = {}
      for _, entry in ipairs(fs.list(job.path, { recursive = true })) do
        if not entry.dir and entry.path:match(job.suffix) then
          for _, lens in ipairs(job.lenses) do
            jobs[#jobs + 1] = { role = "review", path = entry.path, lens = lens }
          end
        end
      end
      if #jobs == 0 then return { dir = job.path, reviews = 0, issues = 0 } end
      local issues = 0
      local results = fan.map(jobs)
      for _, result in ipairs(results) do
        if result.ok then issues = issues + #result.output.issues end
      end
      return { dir = job.path, reviews = #results, issues = issues }
    end,
  },
  run = function(args)
    local lenses, suffix = args.lenses or LENSES, args.suffix or "%.rs$"
    local dirs = {}
    for _, entry in ipairs(fs.list(".")) do
      if entry.dir then dirs[#dirs + 1] = { role = "dir", path = entry.path, lenses = lenses, suffix = suffix } end
    end
    local reviews, issues = 0, 0
    for _, result in ipairs(fan.map(dirs)) do
      if result.ok then reviews, issues = reviews + result.output.reviews, issues + result.output.issues end
    end
    fs.write("review/summary.txt", string.format("%d reviews, %d issues\n", reviews, issues))
    return { dirs = #dirs, reviews = reviews, issues = issues }
  end,
  reduce = function(records)
    local lines = {}
    for _, record in ipairs(records) do
      if record.ok and record.output.lens and #record.output.issues > 0 then
        lines[#lines + 1] = "- " .. record.output.path .. " (" .. record.output.lens .. "): " .. table.concat(record.output.issues, "; ")
      end
    end
    return #records .. " jobs\n" .. table.concat(lines, "\n")
  end,
}
