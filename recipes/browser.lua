-- hrns-plugin: adds
-- Real Chromium in an isolated Docker tool image; all HTTPS and secrets stay with the parent.
local h=hrns
if not host.allow_exec then return end
local text={type='string'}
h.tool {
  name='browser_run',
  description='Run up to 32 real-browser steps for a configured HTTPS action. Each call opens a fresh page; parent cookies persist. '
    ..'Pass action and steps, or plan_path for a saved .browser.json control plan; exactly one form is required. '
    ..'With plan_path, pass plan_sha256 from the save receipt to prevent executing changed plan bytes. '
    ..'Use navigate, fill, click, wait, snapshot or download. Fill credentials with {{secret_name}}, never their values. '
    ..'Snapshot reports page text and controls without input values; optional selector scopes its DOM subtree, max_text_chars=0..16000 limits text (0 keeps controls only). Truncation flags mark omitted text/entries. '
    ..'Selector steps wait 15 seconds by default; timeout_ms may set 1..60000 ms. Missing selectors report selector_not_found and stopped_at. '
    ..'After click, explicitly wait for a selector or text before continuing. Download follows the selected link through the parent broker into save_as. '
    ..'Failed steps stop without replay; inspect returned completed steps and artifact receipts. A non-success PDF GET reports failed_step.http_status and publication=none; it does not prove earlier page actions had no effect.',
  parameters=h.object({action=text,plan_path={type='string',maxLength=512},plan_sha256={type='string',maxLength=64},steps={type='array',maxItems=32,items=h.object({
    op={type='string',enum={'navigate','fill','click','wait','snapshot','download'}},
    url=text,selector=text,value=text,save_as=text,max_text_chars={type='integer',minimum=0,maximum=16000},timeout_ms={type='integer',minimum=1,maximum=60000},
  },{'op'})}},{}),
  run=function(a)
    local plan
    local saved_sha256
    if a.plan_path~=nil then
      if a.action~=nil or a.steps~=nil or #a.plan_path==0 or #a.plan_path>512 then
        return {error='Use plan_path alone for a saved browser plan'}
      end
      local source=host.read(a.plan_path)
      if #source>32768 then return {error='Browser plan exceeds 32 KiB'} end
      if host.text_sha256 then saved_sha256=host.text_sha256(source) end
      if a.plan_sha256~=nil then
        if type(a.plan_sha256)~='string' or #a.plan_sha256~=64 or not a.plan_sha256:match('^[0-9a-f]+$') then
          return {error='plan_sha256 must be a lowercase 64-character SHA-256 digest'}
        end
        if not host.text_sha256 then return {error='plan_sha256 requires Full text digest support'} end
        if saved_sha256~=a.plan_sha256 then
          return {error='Saved browser plan changed since its SHA-256 receipt; no browser steps ran'}
        end
      end
      plan=h.decode(source)
    else
      if a.action==nil or a.steps==nil or a.plan_sha256~=nil then
        return {error='Browser action and steps are required without plan_path'}
      end
      plan={action=a.action,steps=a.steps}
    end
    local r=host.exec({'hrns-browser',h.encode(plan)},60)
    return {exit_code=r.exit_code,report=r.stdout,error=r.stderr,truncated=r.truncated,
      plan_path=a.plan_path,plan_sha256=saved_sha256,
      timed_out=r.timed_out,outcome_unknown=r.outcome_unknown,cleanup_confirmed=r.cleanup_confirmed,
      failure_kind=r.browser_failure_kind,stopped_at=r.browser_stopped_at,
      completed_ops=r.browser_completed_ops,failed_op=r.browser_failed_op,
      selector_preflight_no_effect=r.browser_selector_preflight_no_effect,
      http_status=r.browser_http_status,publication=r.browser_publication}
  end,
}
