-- F4: crawl a site breadth first to a depth, summarizing every page once. The root keeps the visited set between levels,
-- because jobs share no state; each level is one fan.map, so the fan-out follows the links actually found.
-- args: {start = "http://127.0.0.1:8000/index.html", depth = 2, max_pages = 200}
local function absolute(base, link)
  if link:match("^https?://") then return link end
  local origin = base:match("^(https?://[^/]+)")
  if link:sub(1, 1) == "/" then return origin .. link end
  return (base:gsub("[^/]*$", "")) .. link
end
return {
  roles = {
    page = function(job)
      local page = http.get(job.url, { max_bytes = 512 * 1024 })
      local links = {}
      for link in page.body:gmatch('href="([^"#]+)"') do links[#links + 1] = absolute(job.url, link) end
      local title, text = html_text(page.body, 8000)
      local summary = model.complete { prompt = "Summarize in one sentence:\n" .. text, max_tokens = 120 }
      return { url = job.url, title = title, summary = summary, links = links }
    end,
  },
  run = function(args)
    local seen, level, pages = { [args.start] = true }, { { role = "page", url = args.start } }, 0
    for _ = 0, args.depth or 1 do
      if #level == 0 then break end
      local next_level = {}
      for _, result in ipairs(fan.map(level)) do
        pages = pages + 1
        for _, link in ipairs(result.ok and result.output.links or {}) do
          if not seen[link] and pages + #next_level < (args.max_pages or 200) then
            seen[link] = true
            next_level[#next_level + 1] = { role = "page", url = link }
          end
        end
      end
      level = next_level
    end
    return { pages = pages }
  end,
}
