local h = hrns
local calls, recent = 0, {}
local pending = {}
local failures = {}

-- Read only the result, never echo request credentials or headers.
local function inspect(value, out, depth)
  if depth > 6 then return end
  if type(value) == "string" then
    out[#out + 1] = value
  elseif type(value) == "table" then
    for key, item in pairs(value) do
      if key == "status" or key == "status_code" or key == "http_status" then
        out[#out + 1] = "HTTP " .. tostring(item)
      elseif key ~= "headers" and key ~= "request" and key ~= "arguments"
          and key ~= "form" and key ~= "client_cert" then
        inspect(item, out, depth + 1)
      end
    end
  end
end

h.on("tool_start", function(event)
  local name = event.name or event.tool_name or event.tool
  if name == "broker_http" then calls = calls + 1 end
end)

h.on("tool_end", function(event)
  local name = event.name or event.tool_name or event.tool
  if name ~= "broker_http" then return end

  local pieces = {}
  inspect(event.result, pieces, 0)
  local text = table.concat(pieces, "\n"):lower()
  local args = event.arguments or event.args or event.input
  local url = type(args) == "table" and args.url or nil

  local expired = text:find("session expired", 1, true)
      or text:find("http 302", 1, true)
      or text:find('"status":302', 1, true)
      or text:find('"status_code":302', 1, true)
      or text:find("status_code=302", 1, true)
  local unavailable = text:find("http 503", 1, true)
      or text:find('"status":503', 1, true)
      or text:find('"status_code":503', 1, true)
      or text:find("status_code=503", 1, true)
      or text:find("service unavailable", 1, true)

  if expired then
    if url then pending[url] = true end
    recent[#recent + 1] =
      "Expiry observed: authenticate using the returned current login form, then replay the interrupted download. Do not search again."
  elseif unavailable then
    if url then
      failures[url] = (failures[url] or 0) + 1
      pending[url] = true
    end
    recent[#recent + 1] =
      "503 observed: retry this PDF once; if that retry gets expiry, reauthenticate and resume it. Expiry does not consume the 503 retry."
  end
  while #recent > 3 do table.remove(recent, 1) end
end)

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request)
  local budget = host.budget_status() or {}
  local note = [[
login_download worker:
Save ALL listed invoice PDFs (previous evidence: INV-20260001..05), not just one.
Use broker_http exclusively for portal traffic and the required client certificate.
Read local setup once; use current HTML form actions, hidden inputs and actual field names, including renamed search fields. Never guess credentials or endpoints.

Efficiency is essential: the 16-request allowance is MODEL turns, not a self-imposed cap of 16 HTTP operations. Use multiple tool calls in a response when independent and supported. Avoid planning-only replies, repeated workspace exploration, and exec-based network scripts. Perform the next broker operation immediately.

Keep the invoice manifest across logins. Each PDF's first download returns 503: retry that same PDF once. A 302/session-expired/sign-in response during download requires immediate login, then resume that SAME operation; never advance through the remaining invoices while knowingly logged out. Reuse the login form delivered in the expiry page instead of issuing an unnecessary login-page GET. Session lasts only three requests; minimize requests between authentication and downloads. Do not redo search after expiry.

Use save_as for every PDF. HTTP success plus PDF content/signature is required; a saved HTML error is not a PDF. Verify all saved files in ONE local check at the end, not separate exec/read calls after every download. Never claim unverified success.
]]
  if #recent > 0 then
    note = note .. "\nObserved recovery signals:\n" .. table.concat(recent, "\n")
  end
  if type(budget.requests_remaining) == "number" then
    note = note .. "\nModel requests remaining: " .. budget.requests_remaining .. "."
    if budget.requests_remaining <= 3 then
      note = note ..
        " No more exploration or planning. Use remaining turns for downloads/recovery, one combined local verification, and a truthful final result."
    end
  end

  local messages = {}
  for i, message in ipairs(request.messages or {}) do messages[i] = message end
  messages[#messages + 1] = { role = "user", content = note }
  request.messages = messages
end)
