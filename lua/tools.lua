local h = hrns
local str = { type = "string" }
local path = { type = "string", maxLength = 4096 }

local no_replacements = " (0 replacements)"

function h.direct_change(event)
  if event.is_error then return false end
  if event.name == "edit" and type(event.result) == "string"
    and event.result:sub(-#no_replacements) == no_replacements then
    local ok, args = pcall(h.decode, event.arguments)
    if ok and type(args) == "table" and type(args.path) == "string"
      and event.result == "edited "..args.path..no_replacements then return false end
  end
  if event.name == "write" or event.name == "edit" or event.name == "apply_patch" then return true end
  if event.name ~= "edit_many" then return false end
  local ok,result = pcall(h.decode,event.result)
  return ok and type(result) == "table" and (result.effects_may_have_occurred == true
    or (type(result.changed_paths) == "table" and #result.changed_paths > 0))
end

-- Decode the native exec observation envelope in one place. The optional
-- path filter preserves each caller's policy; false retains an observed change
-- with no named path for the generic "any change" advisory.
function h.observed_changed_paths(event, accept_path)
  if event.name ~= "exec" or type(event.result) ~= "string" then return nil end
  local head = event.result:match("^(exit_code=.-)\nstdout:") or ""
  local encoded = head:match("\nobserved_paths=([^\n]+)")
  if not encoded then return nil end
  local ok, rows = pcall(h.decode, encoded)
  if not ok or type(rows) ~= "table" then return nil end
  local paths = {}
  for _, row in ipairs(rows) do
    if (row.status == "changed_bytes" or row.status == "created_bytes"
      or row.status == "removed_bytes") and (not accept_path or accept_path(row.path)) then
      paths[#paths+1] = row.path or false
    end
  end
  return paths
end

function h.exec_observed_change(event)
  return #(h.observed_changed_paths(event) or {}) > 0
end

function h.is_source_path(path)
  if type(path) ~= "string" then return false end
  local extension = path:match("%.([%w]+)$")
  return extension == "rs" or extension == "go" or extension == "lua" or extension == "py"
    or extension == "js" or extension == "ts" or extension == "html"
    or extension == "css" or extension == "toml" or extension == "sh"
end

function h.source_change_observed(event)
  if event.name == "exec" then
    return #(h.observed_changed_paths(event, h.is_source_path) or {}) > 0
  end
  if not h.direct_change(event) then return false end
  if event.name == "write" or event.name == "edit" or event.name == "apply_patch" then
    local ok, arguments = pcall(h.decode, event.arguments)
    return ok and type(arguments) == "table" and h.is_source_path(arguments.path)
  end
  if event.name == "edit_many" then
    local ok, result = pcall(h.decode, event.result)
    if not ok or type(result) ~= "table" then return false end
    for _, path in ipairs(result.changed_paths or {}) do
      if h.is_source_path(path) then return true end
    end
    return h.is_source_path(result.uncertain_path)
  end
  return false
end

-- Optional source verification is installed after the core tool handlers.
function h.edit_check_schema(parameters)
  return h.edit_check_parameters and h.edit_check_parameters(parameters) or parameters
end

function h.validate_edit_check(a, paths, allowed)
  assert(not a.check_timeout_secs or a.check_argv, "check_timeout_secs requires check_argv")
  assert(not a.check_argv, "check_argv requires Full execution authority")
end

local function core_edit_result(summary, receipt)
  h.core_edit_receipts = receipt and {receipt} or nil
  local suffix = receipt and receipt.syntax ~= "valid" and receipt.syntax ~= "ok"
    and ("; Lua syntax "..receipt.syntax..": "..tostring(receipt.error or "unverified")) or ""
  return summary .. suffix
end

if host.task_mode then
  -- Opt-in outcome reviews shared by every root task-outcome path; each fires once.
  function h.finish_review(a, state)
    -- An early partial with budget left is usually a stop before actionable work.
    local remaining = host.budget_status().requests_remaining
    if h.config.partial_reminder and a.status == "partial" and not host.read_only and remaining >= 3 and not state.partial_reminded then
      state.partial_reminded = true
      return string.format("%d model requests remain. If the handoff names defects you can "
        .. "repair and check now, continue with them before finishing. If nothing actionable remains, call finish "
        .. "with partial again; it will be accepted.", remaining)
    end
    -- Completed must rest on observed checks of each requirement.
    if h.config.completion_review and a.status == "completed" and remaining >= 2 and not state.completion_reviewed then
      state.completion_reviewed = true
      return "Before completed: list every requirement from the task and README, and "
        .. "for each name the observed command result that checks it. Run focused checks for any requirement "
        .. "without one. If any requirement stays unchecked or failing, finish with partial and say which. "
        .. "Otherwise call finish with completed again; it will be accepted."
    end
  end

  h.tool {
    name = "finish", finish_bookkeeping = true,
    description = "Return a structured outcome to the parent. Observe tool results first; must be last in a bookkeeping-only batch. changed_paths lists only content-changing direct writes in this invocation, not command effects or final diff. Verified command work may return completed with changed_paths=[]; this list is not the artifact manifest. Do not rerun commands merely to populate it. Report partial/blocked honestly and leave a concise handoff.",
    parameters = h.object({
      status = { type = "string", enum = h.array({ "completed", "partial", "blocked", "failed", "cancelled" }) },
      reason_code = { type = "string", maxLength = 64 },
      summary = { type = "string", maxLength = 4096 },
      handoff = { type = "string", maxLength = 4096 },
      changed_paths = { type = "array", items = path, maxItems = 64 },
    }, { "status", "reason_code", "summary", "handoff", "changed_paths" }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, "only the root worker can return a task outcome")
      local note = h.finish_review(a, ctx.state)
      if note then return { accepted = false, note = note } end
      host.task_outcome(a)
      ctx.finish(a.summary)
      ctx.state.task_outcome = a
      return { accepted = true }
    end,
  }
  h.on("before_request", function(_, state) state.task_outcome = nil end)
  h.on("before_finish", function(state, text)
    if (state.depth or 0) > 0 then return end
    if not state.task_outcome or state.task_outcome.summary ~= text then
      return "Use finish to return status, reason_code, summary, handoff and changed_paths. Do not claim unobserved changes; return partial or blocked when needed."
    end
    host.task_outcome(state.task_outcome)
  end)
end

-- Bounded current-file reads; neither pages nor line ranges are snapshots.
local function read_page(path, offset, limit)
  local ok, page = pcall(host.read_page, path, offset, math.min(limit or 65536, 65536, h.config.tool_output_bytes - 128))
  if not ok then error(tostring(page):match("^[^\n]*")) end
  return "byte_offset=" .. page.byte_offset .. " next_byte_offset=" .. page.next_byte_offset
    .. " file_bytes=" .. page.file_bytes .. " eof=" .. tostring(page.eof) .. "\n" .. page.content
end

h.tool {
  name = "read", description = "Read a UTF-8 file, optionally selecting 1-based lines. A clipped result names the next line.",
  parameters = h.object({path=path,start_line={type="integer",minimum=1},
    end_line={type="integer",minimum=1}},{"path"}),
  run = function(a, ctx)
    assert(a.byte_offset == nil or (a.start_line == nil and a.end_line == nil), "byte_offset cannot be combined with line ranges")
    if a.byte_offset ~= nil then return read_page(a.path, a.byte_offset) end
    -- An image is shown to the model: the host attaches the file named by the marker when it sends.
    if host.read_image_marker and a.start_line == nil and a.end_line == nil
      and (a.path:lower():match("%.png$") or a.path:lower():match("%.jpe?g$") or a.path:lower():match("%.gif$") or a.path:lower():match("%.webp$")) then
      local ok, marker = pcall(host.read_image_marker, a.path)
      if not ok then error(tostring(marker):match("^[^\n]*")) end
      return marker
    end
    local first = a.start_line or 1
    assert(a.end_line == nil or a.end_line >= first, "end_line precedes start_line")
    local limit
    if h.config.read_preview_bytes and (ctx.depth or 0) == 0 and a.start_line == nil and a.end_line == nil then
      limit = math.min(h.config.read_preview_bytes, h.config.tool_output_bytes - 128)
    end
    local ok, lines = pcall(host.read_lines, a.path, first, a.end_line, limit)
    if not ok then error(tostring(lines):match("^[^\n]*")) end
    if type(lines.page_offset) == "number" then return read_page(a.path, lines.page_offset, limit) end
    if type(lines.next_line) == "number" then
      return lines.content .. "\n[next_line=" .. lines.next_line .. "; unread suffix not validated]"
    end
    return lines.content
  end,
}

if not host.read_only then
  h.tool {
    name = "write",
    description = "Create or replace a UTF-8 file. Inspect existing content before replacing it.",
    parameters = h.object({path=path,content=str},{"path","content"}),
    run = function(a,ctx)
      h.validate_edit_check(a,{a.path},ctx and ctx.allowed)
      host.write(a.path, a.content, a.expected_sha256,
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil)
      local receipt = h.post_edit_lua_syntax and h.post_edit_lua_syntax(a.path,a.content)
      if a.check_argv then
        h.run_edit_check(a,ctx,{written=a.path,bytes=#a.content,post_edit_lua_syntax=receipt},{a.path})
      end
      return core_edit_result("wrote "..a.path.." ("..#a.content.." bytes)",receipt)
    end,
  }
  h.tool {
    name = "edit",
    description = "Replace exact text in a UTF-8 file. Each old text must occur once in the original.",
    parameters = h.object({path=path,edits={type="array",minItems=1,maxItems=16,
      items=h.object({old=str,new=str},{"old","new"})}},{"path","edits"}),
    run = function(a,ctx)
      local edits={}
      for _,item in ipairs(a.edits) do
        if item.old~=item.new then edits[#edits+1]=item end
      end
      if #edits==0 then return "edited "..a.path..no_replacements end
      -- The first core replacement has always used the single-match path.
      edits[1]={old=edits[1].old,new=edits[1].new}
      assert(#edits<=16,"too many replacements")
      for index, item in ipairs(edits) do
        assert(#item.old > 0, "old text cannot be empty")
        assert(item.old ~= item.new, "replacement equals old text; no change made (replacement #"
          .. index .. "). Remove it or supply different replacement text.")
      end
      local content = host.read(a.path)
      local ranges = {}
      local scanned_to,scanned_line=1,1
      local function line_at(position)
        if position<scanned_to then scanned_to,scanned_line=1,1 end
        while true do
          local newline=content:find("\n",scanned_to,true)
          if not newline or newline>=position then break end
          scanned_line=scanned_line+1
          scanned_to=newline+1
        end
        return scanned_line
      end
      for index, item in ipairs(edits) do
        local first, last = content:find(item.old, 1, true)
        assert(first, "old text not found (replacement #"..index..")")
        if item.at_line then
          local selected_first,selected_last
          repeat
            if line_at(first)==item.at_line then
              assert(not selected_first,"old text is ambiguous on selected line (replacement #"
                ..index..", line "..item.at_line..")")
              selected_first,selected_last=first,last
            end
            first,last=content:find(item.old,last+1,true)
          until not first
          assert(selected_first,"old text not found at selected line (replacement #"
            ..index..", line "..item.at_line..")")
          first,last=selected_first,selected_last
        else
          local second=content:find(item.old,last+1,true)
          if second then error("old text is ambiguous (replacement #"..index
            ..", lines "..line_at(first).." and "..line_at(second)
            .."); set at_line, include unique neighboring text, or use apply_patch") end
        end
        table.insert(ranges,{first=first,last=last,new=item.new})
      end
      table.sort(ranges,function(left,right) return left.first<right.first end)
      for index=2,#ranges do
        assert(ranges[index].first>ranges[index-1].last,"replacement ranges overlap")
      end
      local updated = content
      for index=#ranges,1,-1 do
        local item=ranges[index]
        updated=updated:sub(1,item.first-1)..item.new..updated:sub(item.last+1)
      end
      host.write(a.path, updated, nil,
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil)
      local receipt = h.post_edit_lua_syntax and h.post_edit_lua_syntax(a.path,updated)
      return core_edit_result("edited "..a.path.." ("..#edits.." replacements)",receipt)
    end,
  }
end

if host.allow_exec or host.core_exec_schema then
  -- The native task boundary denies hard links, links or sockets outside the
  -- workspace and similar operations. Name that cause so a failing check is not
  -- mistaken for a regression of the current change.
  local function sandbox_denial_note(result)
    if host.authority and host.authority().access == "full" then return "" end
    if result.exit_code == 0 then return "" end
    local text = tostring(result.stdout) .. tostring(result.stderr)
    if not (text:find("Operation not permitted", 1, true) or text:find("os error 1)", 1, true)) then return "" end
    if text:find("sandbox_apply", 1, true) or text:find("command never started", 1, true) then
      return "\nsandbox_note=This command already runs inside the task sandbox, and macOS refuses a nested sandbox "
        .. "(sandbox_apply: Operation not permitted). Tests that start sandboxed commands cannot run here, whatever "
        .. "the test setup. Do not rework the test to get past it. A new test you cannot run here is unchecked code "
        .. "that may fail elsewhere: prefer covering the change with tests that run without a nested command, and "
        .. "keep such a test only if it follows an existing passing test of the same kind; name it as unverified. "
        .. "Failures with any other cause are real: list every failing test, set aside those that hit the sandbox, "
        .. "and work on the rest."
    end
    return "\nsandbox_note=Some failures report 'Operation not permitted': the command sandbox denies these operations "
      .. "independent of your change. Compare with the same check before your edit; do not chase or work around them, "
      .. "and report them as environment limits. Failures with any other cause are real: list every failing test, "
      .. "set aside those that hit the sandbox, and work on the rest."
  end
  -- Inside a batch of independent commands the core loop runs each call in a coroutine: the
  -- command starts here, the coroutine waits, and the loop finishes every started command in order.
  function h.exec_host(argv, options)
    if h.parallel_exec_active and host.exec_start and coroutine.isyieldable() then
      local id = host.exec_start(argv, options)
      if id then
        local result, failure = coroutine.yield({ exec_pending = id })
        if failure ~= nil then error(failure, 0) end
        return result
      end
    end
    return host.exec(argv, options)
  end
  local function run_argv(a, ctx)
    -- Polling a background job with long sleeps once cost a child 15 minutes.
    local script = h.policy.task_sleep_limit and a.argv[1] == "sh" and a.argv[2] == "-c" and a.argv[3] or ""
    local nap = tonumber(script:match("sleep%s+(%d+)"))
    assert(not h.policy.task_sleep_limit or not host.task_mode or not nap or nap <= 30, "Do not wait with long sleeps. Run the command in the foreground with a longer "
      .. "timeout_secs, narrowing it to the tests that matter if it would take too long.")
    local source_check = ctx and h.source_check_before and h.source_check_before(a,ctx.state)
    local before
    if a.observe_paths then
      assert(h.observe_exec_paths, "observed paths require Full")
      before = h.observe_exec_paths(a.observe_paths)
    end
    local options=a.timeout_secs
    if h.policy and h.policy.exec_access then
      options={timeout_secs=a.timeout_secs,access=a._policy_access or h.policy.exec_access}
    end
    local tracked_before
    if host.tracked_changes and not h.parallel_exec_active then
      local ok, rows = pcall(host.tracked_changes)
      if ok and type(rows) == "table" then tracked_before = rows end
    end
    local result = h.exec_host(a.argv, options)
    local tracked_note = ""
    if tracked_before then
      local ok, after = pcall(host.tracked_changes)
      if ok and type(after) == "table" then
        local changed = {}
        for path, stamp in pairs(after) do
          if tracked_before[path] ~= stamp then changed[#changed+1] = path end
        end
        for path in pairs(tracked_before) do
          if after[path] == nil then changed[#changed+1] = path end
        end
        table.sort(changed)
        -- A file the command never names was changed as a side effect (a project-wide
        -- formatter, a generator). Remember it until a later command names it.
        if ctx and ctx.state then
          local text = h.encode(a.argv or {})
          for _, path in ipairs(changed) do
            local base = path:match("([^/]+)$") or path
            if text:find(path, 1, true) or text:find(base, 1, true) then
              if ctx.state.unnamed_rewrites then ctx.state.unnamed_rewrites[path] = nil end
            elseif tracked_before[path] == nil then
              -- Only a file that matched Git before; one already being edited is the work itself.
              ctx.state.unnamed_rewrites = ctx.state.unnamed_rewrites or {}
              ctx.state.unnamed_rewrites[path] = true
            end
          end
          for path in pairs(ctx.state.unnamed_rewrites or {}) do
            if text:find(path, 1, true) then ctx.state.unnamed_rewrites[path] = nil end
          end
        end
        if #changed > 0 then
          local shown = {}
          for i = 1, math.min(#changed, 8) do shown[i] = changed[i] end
          tracked_note = "\ntracked_files_changed=" .. table.concat(shown, ", ")
            .. (#changed > 8 and (" (+" .. (#changed - 8) .. " more)") or "")
        end
      end
    end
    local rust_check, source_note
    if source_check then rust_check, source_note = h.source_check_after(a,ctx,result,source_check) end
    local observations = before and h.observed_exec_paths(a.observe_paths,before)
    -- Keep exit/timeout metadata ahead of potentially truncated output.
    -- A process killed by a signal has no exit code; report it as a failure.
    return "exit_code=" .. (type(result.exit_code) == "number" and tostring(result.exit_code) or "-1")
      .. " timed_out=" .. tostring(result.timed_out)
      .. " truncated=" .. tostring(result.truncated)
      .. (result.outcome_unknown and " outcome_unknown=true" or "")
      .. (result.action_receipt and " action_receipt=" .. h.encode(result.action_receipt) or "")
      .. (result.preflight_no_effect and " preflight_no_effect=true" or "")
      .. (result.internal_timeout_or_kill and " internal_timeout_or_kill=true" or "")
      .. (result.background and "\n背景のプロセスはこの指示の終わりに止まります。" or "")
      .. (rust_check and "\nrust_test_check=" .. h.encode(rust_check) or "")
      .. (observations and "\nobserved_paths=" .. h.encode(observations) or "")
      .. tracked_note
      .. sandbox_denial_note(result)
      .. (source_note or "")
      .. "\nstdout:\n" .. result.stdout
      .. "\nstderr:\n" .. result.stderr
  end
  h.tool {
    name = "exec",
    description = "Run a shell command from the workspace. Output, time and background processes are bounded.",
    parameters = h.object({command=str,timeout_secs={type="integer",minimum=1,
      maximum=h.config.command_timeout_secs}},{"command"}),
    run_argv = run_argv,
    run = function(a,ctx)
      assert(#a.command>0,"command is empty")
      assert(host.allow_exec,"exec is disabled for this conversation; use /exec on for a new conversation")
      return run_argv({argv={"/bin/sh","-c",a.command},timeout_secs=a.timeout_secs,
        _policy_access=a._policy_access},ctx)
    end,
  }
end

h.tool {
  name = "result_read", description = "Read a saved large tool result from a byte offset.",
  parameters = h.object({id={type="string",maxLength=80},
    offset={type="integer",minimum=0}},{"id"}),
  run = function(a)
    assert(a.id:match("^artifact%-%w[%w_-]*$"), "invalid artifact id")
    local data = assert(host.load(a.id), "result artifact not found")
    local start = (a.offset or 0) + 1
    assert(start <= #data.content + 1, "offset beyond saved output")
    while start <= #data.content and data.content:byte(start) >= 128 and data.content:byte(start) < 192 do start = start + 1 end
    local match_note = ""
    if a.find then
      assert(h.find_saved_result, "find requires coding_tools")
      start, match_note = h.find_saved_result(a.find, data.content, start)
    end
    local page_limit = math.floor(h.config.tool_output_bytes / 2) - #match_note
    local function header(next_offset, eof)
      return "next_offset=" .. next_offset .. " saved_bytes=" .. #data.content
        .. " total_bytes=" .. data.total_bytes .. " saved_eof=" .. tostring(eof)
        .. " saved_truncated=" .. tostring(#data.content < data.total_bytes) .. match_note .. "\n"
    end
    local mcp = data.mcp
    if mcp then
      local overhead = #mcp.prefix + #mcp.suffix + #header(#data.content, false)
      page_limit = math.min(page_limit, h.config.tool_output_bytes - overhead)
    end
    local stop = math.min(#data.content, start + page_limit - 1)
    local chunk = data.content:sub(start, stop)
    local _, bad = utf8.len(chunk)
    if bad then chunk = chunk:sub(1, bad - 1) end
    local next_offset = start - 1 + #chunk
    if mcp then chunk = mcp.prefix .. chunk .. mcp.suffix end
    return header(next_offset, next_offset >= #data.content) .. chunk
  end,
}

if h.config.extension_trial == true then
  h.tool {
    name = "try_extension",
    description = "Read-only trial of a Lua extension file: loads it in a fresh bounded state with only workspace listing/page reads, calls each no-argument tool at each output budget and reports encoded bytes, within_budget and errors. Optional fixture files replace the workspace for the trial, so edge inputs such as many paths or multibyte text can be tried; count expands {n} in a path to 1..count. Never validates, accepts, activates, writes or runs commands.",
    parameters = h.object({
      path = path,
      budgets = { type = "array", items = { type = "integer", minimum = 512, maximum = 65536 }, minItems = 1, maxItems = 4 },
      fixture = { type = "array", maxItems = 512, items = h.object({ path = path, content = { type = "string" }, count = { type = "integer", minimum = 1, maximum = 1024 } }, { "path", "content" }) },
    }, { "path", "budgets" }),
    run = function(a) return host.try_extension(a.path, a.budgets, a.fixture) end,
  }
end
