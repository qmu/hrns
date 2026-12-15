-- The default status line. Copy to ~/.config/hrns/statusline.lua and edit.
-- Fields: symbol, running, status, root, branch, session, model, effort, account, access, profile, policy, context_remaining,
-- weekly_remaining (branch, effort and the last two may be nil), width.
-- provider and account_label describe the active connection; account is the legacy connection ID.
-- display_width(text) measures cells. Return a string, or a list of strings and
-- {text=, color=} tables. Colours: red green yellow blue magenta cyan white grey dim.
return function(s)
  local function meter(value)
    if not value then return { text = "--", color = "grey" } end
    local color = value >= 50 and "green" or value >= 20 and "yellow" or "red"
    return { text = value .. "% left", color = color }
  end
  local model = s.model .. (s.effort and (" " .. s.effort) or "")
  if s.provider and s.account_label then
    -- A narrow window drops the provider: the model name already implies it.
    local prefix, separator = s.width < 80 and "" or (s.provider .. " · "), " · "
    local account = s.account_label
    local room = s.width - display_width(prefix .. separator .. model)
    if room > 0 and display_width(account) > room then
      while #account > 0 and display_width(account) + 1 > room do
        local last = utf8.offset(account, -1)
        account = account:sub(1, last - 1)
      end
      account = account .. "…"
    end
    model = room > 0 and (prefix .. account .. separator .. model) or (prefix .. model)
  end
  if s.bundle and s.bundle ~= "full" then model = model .. " [bundle:" .. s.bundle .. "]" end
  local context, weekly = meter(s.context_remaining), meter(s.weekly_remaining)
  local context_label, weekly_label = " | C:", " W:"
  local fixed = display_width(model .. " | " .. context_label .. context.text .. weekly_label .. weekly.text)
  local room = s.width - fixed
  if s.provider and room < 1 then
    return {{ text = model, color = "magenta" }}
  end
  local root = s.root
  -- The branch goes first, then a long path gives way from its start, so the meters stay in view.
  local branch = s.branch and (" (" .. s.branch .. ")") or ""
  if display_width(root) + display_width(branch) > room then branch = "" end
  if display_width(root) > room then
    while #root > 0 and display_width(root) + 1 > room do
      root = root:sub((utf8.offset(root, 2) or #root + 1))
    end
    root = "…" .. root
  end
  return {
    { text = model, color = "magenta" },
    { text = " | ", color = "grey" },
    { text = root, color = "blue" },
    { text = branch, color = "white" },
    { text = context_label, color = "grey" },
    context,
    { text = weekly_label, color = "grey" },
    weekly,
  }
end
