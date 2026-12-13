local h = hrns
local inflight, jobs = {}, {}
local expired, started = false, false
local last_signal = ""

local function toolname(e)
  return e.name or e.tool_name or
    (type(e.tool) == "table" and e.tool.name) or e.tool
end

local function arguments(e)
  local a = e.arguments or e.args or e.input
  if type(a) == "table" then return a end
  if type(e.tool) == "table" then
    return e.tool.arguments or e.tool.args
  end
end

local function collect(v, out, depth)
  if depth > 7 then return end
  if type(v) == "string" then
    out[#out + 1] = v
  elseif type(v) == "table" then
    for k, x in pairs(v) do
      if k == "status" or k == "status_code" or k == "http_status" then
        out[#out + 1] = "HTTP " .. tostring(x)
      elseif k ~= "request" and k ~= "arguments" and k ~= "form"
          and k ~= "client_cert" and k ~= "headers" then
        collect(x, out, depth + 1)
      end
    end
  end
end

local function status(text, code)
  return text:find("http " .. code, 1, true)
    or text:find('status":' .. code, 1, true)
    or text:find('status": ' .. code, 1, true)
    or text:find('status_code":' .. code, 1, true)
    or text:find('status_code": ' .. code, 1, true)
    or text:find("status_code=" .. code, 1, true)
    or text:find("status: " .. code, 1, true)
end

h.on("tool_start", function(e)
  if toolname(e) ~= "broker_http" then return end
  inflight[#inflight + 1] = {
    id = e.call_id or e.tool_call_id or e.id,
    args = arguments(e)
  }
end)

h.on("tool_end", function(e)
  if toolname(e) ~= "broker_http" then return end
  local id = e.call_id or e.tool_call_id or e.id
  local a = arguments(e)
  for i, item in ipairs(inflight) do
    if (id and item.id == id) or (not id and i == 1) then
      a = a or item.args
      table.remove(inflight, i)
      break
    end
  end
  local parts = {}
  collect(e.result or e.output or e.response, parts, 0)
  local text = table.concat(parts, "\n"):lower()
  local is_expired = text:find("session expired", 1, true)
    or text:find("session has expired", 1, true)
    or status(text, "302")
  local is_503 = status(text, "503")
    or text:find("service unavailable", 1, true)
  local url = type(a) == "table" and a.url
  local download = type(a) == "table" and
    (a.save_as or (url and
      (url:lower():find("pdf", 1, true) or
       url:lower():find("download", 1, true))))
  if download and url then
    local j = jobs[url] or { url = url, failures = 0 }
    jobs[url] = j
    j.path = a.save_as or j.path
    if is_expired then
      j.state = "blocked by expiry; replay after login"
    elseif is_503 then
      j.failures = j.failures + 1
      j.state = "503: retry now (expiry does not count as retry)"
    elseif e.is_error then
      j.state = "tool error; inspect and recover"
    else
      j.state = "response saved; PDF verification still required"
    end
  end
  if is_expired then
    expired = true
    last_signal = "SESSION EXPIRED. Next portal operation must be login, not another download."
  elseif is_503 then
    last_signal = "503 is expected. Retry affected URLs; do not abandon or mark complete."
  elseif type(a) == "table" and a.form and not download then
    expired = false
    last_signal = "Form submitted. Inspect its result for authentication/search success."
  end
end)

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request)
  local note
  if not started then
    started = true
    note = [[Download every listed invoice PDF using broker_http and the supplied certificate.
Read setup once. Use actual current form names/actions/hidden fields, not remembered names.
Budget is 16 MODEL responses, not 16 HTTP calls. Spend responses on tool calls, not plans.
Important scheduling: batch independent downloads in one response (up to three per authenticated session). Process their results together. A batch may contain both first attempts and 503 retries. Never batch login with downloads: wait for successful login first.
Each PDF initially returns 503; retry once, excluding session-expiry responses from that count. A 302/login HTML means reauthenticate immediately using the returned form, then replay interrupted downloads. Preserve the search manifest across logins; never search again just to renew a session.
Use save_as, overwriting error HTML on retry. Saved file count is NOT success. At the end use ONE exec call to verify all five files begin with %PDF-; repair any failures before reporting completion.]]
  else
    note = "Continue with tools now. Batch independent PDF requests (up to three); no planning-only turn."
  end

  if last_signal ~= "" then note = note .. "\n" .. last_signal end
  if expired then
    note = note .. "\nAuthenticate FIRST using the expiry page's current form and supplied credentials/certificate. Keep all pending invoice URLs."
  end
  local lines = {}
  for _, j in pairs(jobs) do
    lines[#lines + 1] = j.url .. " -> " .. j.state ..
      (j.path and (" [" .. tostring(j.path) .. "]") or "")
  end
  if #lines > 0 then
    table.sort(lines)
    note = note .. "\nDownload ledger (not proof of valid PDFs):\n" .. table.concat(lines, "\n")
  end
  local b = host.budget_status() or {}
  if type(b.requests_remaining) == "number" then
    note = note .. "\nResponses left: " .. b.requests_remaining ..
      ". Prioritize recovery/download batches; verify all files in one local call."
  end
  local messages = {}
  for i, m in ipairs(request.messages or {}) do messages[i] = m end
  messages[#messages + 1] = { role = "user", content = note }
  request.messages = messages
end)
