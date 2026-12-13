-- Offline probe for `hrns fan`: fetch a mock page, call the fixture model, return checked JSON.
return {
  schema = { type = "object", required = { "url", "status", "chars" },
    properties = { status = { type = "integer", enum = { 200 } }, chars = { type = "integer" } } },
  run = function(job)
    if job.spin then while true do end end
    if job.explode then error("boom", 0) end
    if job.bad_output then return { url = job.url } end
    local page = http.get(job.url, { timeout_ms = job.timeout_ms or 60000 })
    if page.status ~= 200 then error("HTTP " .. page.status, 0) end
    local title, text = html_text(page.body)
    local reply = job.no_model and "{}" or model.complete { prompt = text }
    json.decode(reply)
    return { url = job.url, status = page.status, title = title, chars = #text }
  end,
  reduce = function(results)
    local lines = {}
    for _, result in ipairs(results) do lines[#lines + 1] = result.id .. " " .. tostring(result.ok) end
    return table.concat(lines, "\n")
  end,
}
