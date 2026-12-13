local h = hrns
local turns = 0

local instructions = [[
You are the login_download worker. Recover autonomously and download EVERY
listed invoice PDF using broker_http. The previous run found INV-20260001
through INV-20260005 but failed because it did not renew expired sessions.

Protocol:
1. Inspect the current portal/login HTML and broker_http tool schema. Use the
   required client certificate on every portal request. Preserve the broker's
   session/cookie mechanism. Never print credentials or certificate secrets.
2. Read actual form actions, methods, input names, hidden values and CSRF tokens
   from the latest page. Field names can change: never reuse a guessed or stale
   search/login field. Authenticate, then submit the current search form.
3. Keep a durable checklist in your working context: every listed invoice ID,
   its download URL, intended local filename, whether its one 503 retry has been
   used, and whether a PDF was actually saved. Reuse already discovered download
   URLs after reauthentication unless the portal indicates they are invalid.
4. For each outstanding PDF, call broker_http with save_as and the certificate.
   Inspect status, redirects, content type and available file evidence.
   A 302, redirect to sign-in, or HTML saying "session expired, sign in" means
   authentication expired, NOT a missing invoice or a successful download.
   Fetch/inspect the current sign-in form as needed, log in again with current
   fields/tokens, then resume that SAME outstanding download. Repeat recovery
   whenever necessary; a session lasts only three requests.
5. The first download attempt for each PDF returns 503. Retry that PDF once.
   If expiry interrupts the retry, reauthenticate and resume it: an
   authentication failure does not consume the PDF's transient-error retry.
   Do not restart the entire invoice list or retry files already verified.
6. Mark an invoice complete only after a successful PDF response was saved to
   its intended path. Login/error HTML written to a .pdf path is NOT a PDF;
   replace it on retry. Use existing response metadata and, where necessary,
   read/exec to verify a PDF signature and nonempty saved file.
7. Finish only when every listed invoice is saved and verified. Report IDs and
   paths concisely. If genuinely blocked or out of budget, report partial status
   and exact outstanding IDs honestly, never claim that redirects were downloads.

Efficiency: work within 16 worker requests. Make multiple independent tool calls
in a turn when safe, but serialize requests sharing the expiring portal session.
Do not spend turns narrating, repeatedly listing files, or rediscovering completed
work. Reauthentication is mandatory recovery, not a reason to stop. Do not bypass
broker_http with exec or another network client.
]]

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request, state)
  turns = turns + 1
  local budget = host.budget_status()
  local remaining = budget and budget.requests_remaining
  local note = instructions
    .. "\nWorker request " .. tostring(turns) .. " of the 16-request target."
  if type(remaining) == "number" and remaining <= 2 then
    note = note .. "\nActual request budget is nearly exhausted. Prioritize pending "
      .. "downloads and necessary authentication recovery now; use available "
      .. "tool calls efficiently, then give an evidence-based completion report."
  end

  local messages = {}
  for i, message in ipairs(request.messages or {}) do
    messages[i] = message
  end
  messages[#messages + 1] = { role = "user", content = note }
  request.messages = messages
end)
