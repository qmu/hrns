local h = hrns

-- A Full coding task can spend its remaining budget polishing an edit and
-- leave no request to observe a check. Offer one transient reminder after an
-- edit and one final deferral for a pending check; the model still decides
-- which checks are relevant.
local edited, edit_notice = {}, {}
local checked_edit_cycle, late_edit_pending, finish_followup = {}, {}, {}
local edit_notice_text = "A source edit was observed. "
  .. "Complete any known dependent edits, then run the requested focused behavioral check while "
  .. "there is still budget to inspect its result and repair a failure. "
  .. "Do not treat a passing compile check or an unrun test as behavioral verification. "
  .. "Keep a later response for an accurate final report; do not repeat checks already observed."
local command_notice_text = "The last command may have changed workspace files. "
  .. "Inspect its result and the changed files, then run a focused behavioral check if source changed. "
  .. "Leave enough budget to inspect and repair a failed check and give an accurate final report. "
  .. "This is an advisory; command success alone does not establish a file change or behavioral correctness."
local function possible_command_edit(argv)
  local name = h.argv_name(argv)
  if not name then return false end
  if name == "python" or name == "python3" or name == "perl" or name == "ruby"
    or name == "node" or name == "apply_patch" or name == "rustfmt" then return true end
  if name == "cargo" then return argv[2] == "fmt" or argv[2] == "fix" end
  if name == "git" then
    return argv[2] == "apply" or argv[2] == "checkout" or argv[2] == "restore"
  end
  if name == "sed" then
    for _,arg in ipairs(argv) do if arg == "-i" or arg:match("^%-i") then return true end end
  end
  local script = h.shell_script(argv)
  if script then
    return script:find(">",1,true) ~= nil or script:find("apply_patch",1,true) ~= nil
      or script:find("sed -i",1,true) ~= nil or script:find("python",1,true) ~= nil
      or script:find("perl",1,true) ~= nil or script:find("cargo fmt",1,true) ~= nil
      or script:find("rustfmt",1,true) ~= nil
  end
  return false
end
h.on("run_start", function(_, state)
  edited[state.id], edit_notice[state.id] = nil, nil
  checked_edit_cycle[state.id], late_edit_pending[state.id], finish_followup[state.id] = nil, nil, nil
end)
h.on("tool_end", function(event, state)
  if host.task_mode or (state.depth or 0) ~= 0
    or event.is_error then return end
  if h.direct_change(event) then
    if not h.source_change_observed(event) then return end
    edited[state.id] = edit_notice_text
    if checked_edit_cycle[state.id] then late_edit_pending[state.id] = true end
  elseif event.name == "exec" then
    -- A command separates edit/check cycles. A later direct edit needs a fresh
    -- reminder even if one was delivered for an earlier change in this turn.
    if edited[state.id] == edit_notice_text then checked_edit_cycle[state.id] = true end
    late_edit_pending[state.id] = nil
    edited[state.id], edit_notice[state.id] = nil, nil
    local ok,args = pcall(h.decode,event.arguments)
    if h.exec_observed_change(event) then
      if h.source_change_observed(event) then edited[state.id] = edit_notice_text end
    elseif ok and type(args) == "table" and possible_command_edit(h.exec_argv(args)) then
      edited[state.id] = edited[state.id] or command_notice_text
    end
  end
end)

h.on("before_finish", function(state)
  if h.policy and h.policy.verify == false then return end
  if host.task_mode or (state.depth or 0) ~= 0
    or not host.allow_exec
    or (state.source_edit_needs_explicit_finish and type(state.source_edit_receipts)=="table"
      and not state.source_edit_needs_check and not state.source_edit_failed_check)
    or not (late_edit_pending[state.id] or state.source_edit_needs_check)
    or finish_followup[state.id] or (state.finish_deferrals or 0) >= 2 then return end
  for _,task in ipairs(state.plan or {}) do
    if task.status == "pending" or task.status == "in_progress" then return end
  end
  local budget = host.budget_status()
  if budget.requests_remaining < 2 or budget.token_threshold_remaining < 8192 then return end
  finish_followup[state.id] = true
  local advice = "Run one focused check while budget remains"
  if state.source_edit_extensions and state.source_edit_extensions.rs then
    advice = "Run a focused verification for the edited Rust code (for Cargo projects, a direct cargo check or cargo test for the changed target)"
  end
  return "A source edit still lacks an observed relevant check after the latest change. "
    .. advice .. ", inspect its result, "
    .. "and repair any failure. If a check is unavailable, give a truthful final report that names the limit."
end)
h.on("before_request", function(request, state)
  if h.policy and h.policy.guidance == false then return end
  if host.task_mode or (state.depth or 0) ~= 0
    or not edited[state.id] or edit_notice[state.id] then return end
  local offered = false
  for _,tool in ipairs(type(request.tools) == "table" and request.tools or {}) do
    if tool["function"] and tool["function"].name == "exec" then offered = true end
  end
  if not offered then return end
  local messages = h.array({})
  for _,message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, {role="system", content=edited[state.id]})
  request.messages = messages
end)

function h.mark_delivered_edit_notice(state, request)
  if not edited[state.id] or edit_notice[state.id] then return end
  for _,message in ipairs(request.messages) do
    if message.role == "system" and message.content == edited[state.id] then
      edit_notice[state.id] = true
      return
    end
  end
end

-- Dependency selection is normally editable workspace state, not an authority
-- boundary. Offer one bounded reconsideration, never network/sandbox escalation.
local missing_dependencies, dependency_block_noticed = {}, {}
h.on("run_start", function(_, state)
  missing_dependencies[state.id], dependency_block_noticed[state.id] = nil, nil
end)
h.on("tool_end", function(event, state)
  if host.task_mode or (state.depth or 0) ~= 0 then return end
  if event.name ~= "exec" and event.name ~= "edit" and event.name ~= "edit_many" then return end
  local ok, args = pcall(h.decode, event.arguments)
  if not ok or type(args) ~= "table" then return end
  local argv = event.name == "exec" and h.exec_argv(args) or args.check_argv
  if h.argv_name(argv) ~= "cargo" then return end
  local result = event.result
  if event.name ~= "exec" then
    local decoded, checked = pcall(h.decode, result)
    result = decoded and type(checked) == "table" and checked.check_result or nil
  end
  local code = type(result) == "string" and result:match("^exit_code=(%-?%d+) timed_out=false truncated=false")
  missing_dependencies[state.id] = code and tonumber(code) ~= 0
    and result:find("no matching package named", 1, true) ~= nil
    and not result:find("sandbox_note", 1, true) or nil
end)

h.on("before_finish", function(state)
  if h.policy and h.policy.verify == false then return end
  if not host.task_mode and (state.depth or 0) == 0
    and state.finish_status == "blocked" and missing_dependencies[state.id]
    and not dependency_block_noticed[state.id] and not host.read_only and host.allow_exec then
    local budget = host.budget_status()
    if budget.requests_remaining >= 2 and budget.token_threshold_remaining >= 8192
      and (type(budget.wall_time_remaining_ms) ~= "number" or budget.wall_time_remaining_ms > 30000) then
      dependency_block_noticed[state.id] = true
      return "The observed Cargo failure is an unavailable selected dependency. Before treating it as an external blocker, "
        .. "check whether the task permits replacing that dependency with an available implementation or changing the code/manifest "
        .. "within this workspace. Do not enable network access, alter parent package sources, bypass sandbox limits, weaken tests, "
        .. "or change a dependency explicitly required by the user. If no permitted alternative exists, finish blocked again "
        .. "and state the exact requirement or capability that prevents progress."
    end
  end
end)

-- A child once fixed the hidden test it was given, broke an existing test in the
-- module it edited and never ran that module's tests. For Rust edits under src/,
-- the finish asks once for the edited module's tests when only filtered runs were seen.
local function rust_module(path)
  local inner = type(path) == "string" and path:match("^src/(.+)%.rs$")
  if not inner or inner == "main" or inner == "lib" then return nil end
  local module = inner:match("^([^/]+)/") or inner
  return module:match("^[%a_][%w_]*$") and module or nil
end
local function cargo_test_filters(arguments)
  local ok, args = pcall(h.decode, arguments)
  local words = ok and h.exec_argv(args)
  if type(words) ~= "table" then return nil end
  if words[1] == "sh" and words[2] == "-c" and type(words[3]) == "string" then
    local script = words[3]
    if script:find("[\r\n|;&`$<>]") then return nil end
    words = {}
    for word in script:gmatch("%S+") do words[#words + 1] = word end
  end
  if h.argv_name(words) ~= "cargo" or words[2] ~= "test" then return nil end
  local filters, limited, pending, libtest = {}, false, nil, false
  local cargo_values = { ["--features"]=true, ["-F"]=true, ["--jobs"]=true, ["-j"]=true,
    ["--target"]=true, ["--target-dir"]=true, ["--profile"]=true, ["--manifest-path"]=true,
    ["--message-format"]=true, ["--color"]=true, ["--config"]=true,
    ["--test"]=true, ["--bin"]=true, ["--example"]=true, ["--bench"]=true,
    ["--package"]=true, ["-p"]=true, ["--exclude"]=true }
  local selectors = { ["--test"]=true, ["--example"]=true,
    ["--bench"]=true, ["--exclude"]=true, ["--doc"]=true, ["--no-run"]=true }
  local cargo_flags = { ["--offline"]=true, ["--locked"]=true, ["--frozen"]=true,
    ["--release"]=true, ["--all-features"]=true, ["--no-default-features"]=true,
    ["--workspace"]=true, ["--all"]=true, ["--all-targets"]=true, ["--lib"]=true, ["--quiet"]=true,
    ["-q"]=true, ["--verbose"]=true, ["-v"]=true, ["-vv"]=true,
    ["--no-fail-fast"]=true, ["--keep-going"]=true, ["--timings"]=true }
  local test_values = { ["--skip"]=true, ["--test-threads"]=true,
    ["--format"]=true, ["--color"]=true, ["--logfile"]=true }
  local test_flags = { ["--include-ignored"]=true, ["--nocapture"]=true,
    ["--no-capture"]=true, ["--show-output"]=true, ["--quiet"]=true, ["-q"]=true }
  for index = 3, #words do
    local word = words[index]
    if pending then
      if pending == "--manifest-path" and word ~= "Cargo.toml" and word ~= "./Cargo.toml" then limited = true end
      pending = nil
    elseif word == "--" then libtest = true
    elseif word:sub(1, 1) == "-" then
      local option, value = word:match("^(%-%-[^=]+)=(.*)$")
      option = option or word
      if libtest then
        if option == "--skip" or not (test_values[option] or test_flags[option]) then limited = true end
        if test_values[option] and not value then pending = option end
      else
        if selectors[option] then limited = true end
        if option == "--manifest-path" and value and value ~= "Cargo.toml" and value ~= "./Cargo.toml" then limited = true end
        if cargo_values[option] then
          if not value then pending = option end
        elseif not (cargo_flags[option] or selectors[option] or word:match("^%-j%d+$")) then
          -- Unknown/target-selecting options cannot silently certify every module.
          limited = true
        end
      end
    else filters[#filters + 1] = word end
  end
  return filters, limited
end
local function rust_edit_paths(event)
  if event.name == "edit_many" then
    local ok, result = pcall(h.decode, event.result)
    if ok and type(result) == "table" then
      return result.changed_paths or {}, result.uncertain_path
    end
  elseif h.direct_change(event) then
    local ok, args = pcall(h.decode, event.arguments)
    if ok and type(args) == "table" then return {args.path} end
  end
  return {}
end
local function file_receipt(path)
  local ok, receipt = pcall(host.file_receipt, path, false)
  if ok and type(receipt) == "table" and type(receipt.sha256) == "string"
    and type(receipt.bytes) == "number" then return receipt end
  return false
end
local function track_rust_edit(state, path, uncertain)
  local module = rust_module(path)
  if not module then return end
  state.rust_edited = state.rust_edited or {}
  if not h.source_receipt then
    local receipts = state.verify_rust_receipts or {}
    local entry = receipts[module]
    if not entry or not entry.paths then
      -- Older sessions may already have edits with only one retained receipt.
      entry = {paths={}, incomplete=state.rust_edited[module] ~= nil}
      receipts[module] = entry
    end
    local count = state.verify_rust_receipt_count or 0
    if entry.paths[path] ~= nil or count < 32 then
      if entry.paths[path] == nil then state.verify_rust_receipt_count = count + 1 end
      entry.paths[path] = not uncertain and file_receipt(path) or false
    else
      entry.incomplete = true
    end
    state.verify_rust_receipts = receipts
  end
  state.rust_edited[module] = "unchecked"
  state.rust_filtered_tests_seen = nil
end
local function rust_receipts_match(state, module)
  local entry = (state.verify_rust_receipts or {})[module]
  if not entry or entry.incomplete or not entry.paths or next(entry.paths) == nil then return false end
  for path, prior in pairs(entry.paths) do
    local current = prior and file_receipt(path)
    if not current or prior.sha256 ~= current.sha256 or prior.bytes ~= current.bytes then return false end
  end
  return true
end
h.on("tool_end", function(event, state)
  if event.is_error then return end
  if event.name == "write" or event.name == "edit" or event.name == "edit_many" or event.name == "apply_patch" then
    local paths, uncertain = rust_edit_paths(event)
    for _, path in ipairs(paths) do track_rust_edit(state, path, false) end
    track_rust_edit(state, uncertain, true)
  elseif event.name == "exec" and type(state.rust_edited) == "table" then
    if type(event.result) ~= "string" or not event.result:match("^exit_code=0 timed_out=false") then return end
    local filters, limited = cargo_test_filters(event.arguments)
    if not filters then return end
    if #filters > 0 or limited then state.rust_filtered_tests_seen = true end
    for module in pairs(state.rust_edited) do
      local matched = #filters == 0
      for _, filter in ipairs(filters) do
        if filter == module or filter == module .. "::" then matched = true; break end
      end
      if matched and not limited then
        local bound = h.source_receipt or rust_receipts_match(state, module)
        state.rust_edited[module] = bound and "checked" or "unchecked"
      end
    end
  end
end)
h.on("before_finish", function(state)
  if (h.policy and h.policy.verify == false) or (state.depth or 0) ~= 0 or type(state.rust_edited) ~= "table"
    or not state.rust_filtered_tests_seen or state.module_tests_asked then return end
  local present, manifest = pcall(host.read, "Cargo.toml")
  if not present or type(manifest) ~= "string" or #manifest == 0 then return end
  local unchecked = {}
  for module, status in pairs(state.rust_edited) do
    if status == "unchecked" then unchecked[#unchecked + 1] = module end
  end
  if #unchecked == 0 then return end
  table.sort(unchecked)
  state.module_tests_asked = true
  return "You edited Rust code under src/" .. table.concat(unchecked, ", src/") .. " but ran cargo test only with filters or options that "
    .. "do not establish a full run of that module. Run its tests now, for example `cargo test --all-features " .. unchecked[1] .. "`, and fix any "
    .. "existing test your change broke; then finish. If the sandbox refuses those tests, finish and say so."
end)
