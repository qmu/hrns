-- F10: check every link in the Markdown under a directory, with no model at all.
-- args: {dir = "docs"}
return {
  roles = {
    link = function(job)
      local ok, page = pcall(http.get, job.url, { max_bytes = 1024, timeout_ms = 10000 })
      return { url = job.url, status = ok and page.status or 0 }
    end,
  },
  run = function(args)
    local where, jobs = {}, {}
    for _, entry in ipairs(fs.list(args.dir, { recursive = true })) do
      if not entry.dir and entry.path:match("%.md$") then
        for url in fs.read(entry.path):gmatch("%((https?://[^%s%)]+)%)") do
          if not where[url] then where[url] = {}; jobs[#jobs + 1] = { role = "link", url = url } end
          table.insert(where[url], entry.path)
        end
      end
    end
    local broken = {}
    for index, result in ipairs(fan.map(jobs)) do
      local status = result.ok and result.output.status or 0
      if status < 200 or status >= 400 then broken[#broken + 1] = { url = jobs[index].url, files = where[jobs[index].url] } end
    end
    fs.write("broken-links.json", json.encode(broken))
    return { links = #jobs, broken = #broken }
  end,
}
