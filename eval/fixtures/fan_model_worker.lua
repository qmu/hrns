-- One mock page, one real model call, one number back: width, not summary quality.
return {
  schema = { type = "object", required = { "answer" }, properties = { answer = { type = "string", minLength = 1 } } },
  run = function(job)
    local page = http.get(job.url, { timeout_ms = 60000 })
    if page.status ~= 200 then error("HTTP " .. page.status, 0) end
    return { answer = model.complete { prompt = "Reply with the number " .. job.n .. " and nothing else.", max_tokens = 16 } }
  end,
}
