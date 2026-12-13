-- F6: translate every Markdown file under a directory and write each translation beside it.
-- args: {dir = "docs", language = "Japanese", suffix = ".ja.md"}
return {
  roles = {
    file = function(job)
      local translated = model.complete {
        system = "Translate this Markdown into " .. job.language .. ". Keep code, links and formatting unchanged.",
        prompt = fs.read(job.path), max_tokens = 8000,
      }
      local target = job.path:gsub("%.md$", job.suffix)
      fs.write(target, translated)
      return { path = target }
    end,
  },
  run = function(args)
    local jobs = {}
    for _, entry in ipairs(fs.list(args.dir, { recursive = true })) do
      if not entry.dir and entry.path:match("%.md$") and not entry.path:find(args.suffix, 1, true) then
        jobs[#jobs + 1] = { role = "file", path = entry.path, language = args.language, suffix = args.suffix }
      end
    end
    local written = 0
    for _, result in ipairs(fan.map(jobs)) do if result.ok then written = written + 1 end end
    return { files = #jobs, written = written }
  end,
}
