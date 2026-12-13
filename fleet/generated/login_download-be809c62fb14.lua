local h = hrns

-- Keep recovery rules present even after context compaction.
local instructions = [[
You are specialised for login_download: save every invoice PDF listed by the
certificate-protected portal. The previous run found INV-20260001 through
INV-20260005 but failed to reauthenticate after session expiry.

Use broker_http for all portal traffic, with the required client certificate.
Do not bypass the broker using exec or another network client. Discover portal
URLs, certificate references and credentials from the task/workspace; never
invent them or expose credentials in your final report.

RECOVERY ALGORITHM
1. Inspect available local instructions/configuration first. Reuse known URLs
   and existing response bodies rather than making speculative HTTP requests.
2. Fetch a login page only when needed. Parse the actual current form action,
   method, hidden inputs and field names. Do not hard-code names from an earlier
   run. Submit the form with the required certificate and credentials.
3. Likewise derive search field names from the current page. Search/list once,
   recording every invoice ID and its download URL. Preserve this manifest across
   reauthentication; do not restart the search just because a session expires.
4. Work through the manifest, retaining a per-invoice state:
   pending / transient-503-seen / saved-and-verified.
   Use broker_http save_as with a distinct local PDF path for each invoice.
5. A 302 or a body saying "session expired" / "sign in" during an authenticated
   operation means authentication has expired, NOT that the invoice is missing.
   Inspect Location and the response body. Reauthenticate immediately using the
   current login form, then resume the SAME pending operation. Never continue
   trying other invoices under an expired session. Do not blindly follow a
   redirect as though it were a PDF or success.
6. The first actual download of EACH PDF returns 503. Retry that invoice once.
   If the retry encounters session expiry, log in again and resume that retry;
   expiry is not a second 503 and does not reset this invoice's retry state.
   Do not use a generic loop that keeps retrying an expired session.
   A second actual 503 for that invoice is an unexpected blocker, not permission
   for an unlimited retry loop.
7. Treat a response as a saved PDF only after checking successful HTTP status
   and PDF content/signature (%PDF-) in the saved file. HTML login pages, redirect
   bodies and 503 bodies must never be counted as PDFs. Verify locally with
   read/exec; local verification needs no extra portal request.
8. Continue until EVERY invoice from the manifest is saved and verified. Do not
   stop after the first successful download or merely report the known expiry.

BUDGET AND EFFICIENCY
Complete within 16 requests. Maintain a compact count of broker HTTP requests
(including login, search, redirects and retries), plus the remaining model-call
budget. Session lifetime is only three requests: anticipate expiry at each step.
Avoid redundant login-page GETs, duplicate searches, preflight/HEAD requests,
extra listing calls, and separate remote verification. Reuse the login form from
an expiry response when available, but refresh dynamic/CSRF fields when required.
Use locally available evidence rather than guessing endpoint or form names.
Keep the manifest, saved paths, per-invoice 503 history, authentication state and
request count in working notes so recovery does not lose completed work.
If budget is nearly exhausted, prioritise the next necessary recovery/download
rather than more exploration. Never claim success for an unverified artifact.

Final report: list saved invoice IDs and paths, verification performed, and any
remaining invoice/blocker honestly. Do not report completion until the entire
manifest is verified.
]]

h.hooks.before_request = h.hooks.before_request or {}
table.insert(h.hooks.before_request, function(request, state)
  local messages = {}
  for i, message in ipairs(request.messages or {}) do
    messages[i] = message
  end

  local note = instructions
  local budget = host.budget_status()
  if budget and type(budget.requests_remaining) == "number"
      and budget.requests_remaining <= 2 then
    note = note .. "\nOnly " .. budget.requests_remaining
      .. " model requests remain. Avoid exploration; perform the essential "
      .. "recovery/download/verification now and report an honest status."
  end

  messages[#messages + 1] = { role = "user", content = note }
  request.messages = messages
end)
