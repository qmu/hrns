-- fan-100 benchmark worker (eval/fan100.py, docs/comparison-suite.md): one URL in, one summary out.
-- The host fetches the page and strips the HTML; the model gets the same summary rule as every other arm.
return {
  schema = {
    type = "object",
    required = { "url", "summary" },
    properties = {
      url = { type = "string", minLength = 8 },
      summary = { type = "string", minLength = 1, maxLength = 4000 },
    },
  },

  run = function(job)
    local page = http.get(job.url, { max_bytes = 256 * 1024, timeout_ms = 30000 })
    if page.status ~= 200 then error("HTTP " .. page.status, 0) end
    local title, text = html_text(page.body, 12000)
    page = nil
    local reply = model.complete {
      prompt = job.rule .. "\n\nURL: " .. job.url .. "\nTitle: " .. title .. "\n\nPage text:\n" .. text,
      max_tokens = 400,
    }
    return { url = job.url, summary = reply }
  end,

  reduce = function(results)
    local passed = 0
    for _, result in ipairs(results) do
      if result.ok then passed = passed + 1 end
    end
    return string.format("%d of %d pages summarized.", passed, #results)
  end,
}
