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
local function observed_changed_paths(event, accept_path)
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
  return #(observed_changed_paths(event) or {}) > 0
end

local function source_path(path)
  if type(path) ~= "string" then return false end
  local extension = path:match("%.([%w]+)$")
  return extension == "rs" or extension == "go" or extension == "lua" or extension == "py"
    or extension == "js" or extension == "ts" or extension == "html"
    or extension == "css" or extension == "toml" or extension == "sh"
end

local function direct_source_change(event)
  if event.name == "exec" then
    return #(observed_changed_paths(event, source_path) or {}) > 0
  end
  if not h.direct_change(event) then return false end
  if event.name == "write" or event.name == "edit" or event.name == "apply_patch" then
    local ok, arguments = pcall(h.decode, event.arguments)
    return ok and type(arguments) == "table" and source_path(arguments.path)
  end
  if event.name == "edit_many" then
    local ok, result = pcall(h.decode, event.result)
    if not ok or type(result) ~= "table" then return false end
    for _, path in ipairs(result.changed_paths or {}) do
      if source_path(path) then return true end
    end
    return source_path(result.uncertain_path)
  end
  return false
end

-- Share the outcome gate's classifier with transient verification advice.
h.source_change_observed = direct_source_change

-- A successful no-op is not a check of an edited source file. This only
-- recognizes direct, inspectable tool invocations; shell wrappers and custom
-- scripts remain the agent's responsibility and cannot clear the outcome gate.
-- Failing Rust/libtest names in complete command output ("test x ... FAILED").
local function failed_test_names(stdout)
  local names, count = {}, 0
  for line in tostring(stdout):gmatch("[^\n]+") do
    local name = line:match("^test (%S+) %.%.%. FAILED$")
    if name and not names[name] then
      names[name] = true; count = count + 1
      if count > 256 then return nil end
    end
  end
  return count > 0 and names or nil
end

-- Advisory only: do not turn test output into authority or a new completion gate.
local function test_expectation_note(result, state)
  if not state or state.test_expectation_noted or result.exit_code == 0
    or result.timed_out or result.truncated or result.outcome_unknown
    or not failed_test_names(result.stdout) then return "" end
  state.test_expectation_noted = true
  return "\ntest_review=Before changing an assertion or expected output, derive the expected behavior from the user requirements. "
    .. "Fix the implementation unless the existing test contradicts those requirements; explain that contradiction if correcting the test. "
    .. "Derive new regression-test expectations independently of the current implementation. Do not skip or weaken failing tests to obtain green results."
end

local function fixture_exhaustion_note(result, state)
  if result.exit_code == 0 or not state or state.fixture_exhaustion_noted then return "" end
  local output=tostring(result.stdout)..tostring(result.stderr)
  if not output:find("offline fixture exhausted",1,true) then return "" end
  state.fixture_exhaustion_noted=true
  return "\nfixture_note=This test exhausted its scripted model replies. Completion or verification feedback can "
    .. "request another reply. Inspect the fixture's expected conversation: supply its expected follow-up replies "
    .. "or assert the intended incomplete outcome. Preserve the behavior under test and its verification gates."
end

-- Language families a direct check command can observe. A check covers only
-- its own families; mixed edits need each family checked (possibly by
-- different commands).
local function source_check_families(argv)
  local name = h.argv_name(argv)
  local allowed = {
    cargo = {rs=true,lua=true,toml=true},
    go = {go=true},
    npm = {js=true,ts=true,html=true,css=true},
    pnpm = {js=true,ts=true,html=true,css=true},
    yarn = {js=true,ts=true,html=true,css=true},
    pytest = {py=true}, pytest3 = {py=true},
  }
  if name == "cargo" and not (argv[2] == "test" or argv[2] == "check" or argv[2] == "build"
    or argv[2] == "clippy") then return nil end
  if (name == "python3" or name == "python") then
    -- Directly running a Python test or check script, not -c or a REPL.
    if type(argv[2]) == "string" and argv[2]:match("%.py$") and not argv[2]:match("^%-") then
      return {py=true}
    end
    return nil
  end
  return allowed[name]
end

local function source_check_command(arguments, extensions)
  local ok, args = pcall(h.decode, arguments)
  local argv = ok and h.exec_argv(args)
  if type(argv) ~= "table" or type(argv[1]) ~= "string" then return false end
  local name = h.argv_name(argv)
  -- A successful information-only invocation never checked edited bytes.
  for i = 2, #argv do
    local arg = argv[i]
    if type(arg) ~= "string" then return false end
    if arg == "--help" or arg == "-h" or arg == "--version" or arg == "-V"
      or arg == "--list" or arg == "--collect-only" or arg == "--co"
      or arg == "--fixtures" or arg == "--fixtures-per-test"
      or arg == "--showconfig" or arg == "--show-config" then return false end
  end
  if type(extensions) == "table" then
    local families = source_check_families(argv)
    if not families then return false end
    for extension in pairs(extensions) do
      if extension ~= "lua" and not families[extension] then return false end
    end
  end
  if (name == "python3" or name == "python") then return source_check_families(argv) ~= nil end
  if name == "cargo" then
    return argv[2] == "test" or argv[2] == "check" or argv[2] == "build"
      or argv[2] == "clippy"
  end
  if name == "go" then return argv[2] == "test" or argv[2] == "build" end
  if name == "npm" or name == "pnpm" or name == "yarn" then
    return argv[2] == "test" or argv[2] == "build"
  end
  if name == "pytest" or name == "pytest3" then return true end
  return false
end

-- A standalone libtest run is useful evidence only when its binary and edited
-- inputs are bound to a successful compiler invocation. Keep shell commands,
-- ambiguous dependency paths and zero-test runs outside this observation.
local function rust_workspace_path(value)
  if type(value) ~= "string" or not value:match("^[%w_./-]+$") or value:sub(1,1) == "/" then return nil end
  local parts = {}
  for part in value:gmatch("[^/]+") do
    if part == ".." then return nil end
    if part ~= "." then parts[#parts+1] = part end
  end
  return #parts > 0 and table.concat(parts,"/") or nil
end

local function rust_test_output(argv)
  if h.argv_name(argv) ~= "rustc" then return nil end
  local test, emit, output, input = false, false, nil, false
  for i=2,#argv do
    local arg=argv[i]
    if type(arg) ~= "string" then return nil end
    if arg == "--help" or arg == "-h" or arg == "--version" or arg == "-V"
      or arg:match("^%-%-print") or arg:match("^%-%-explain") then return nil end
    if arg == "--test" then test=true end
    if arg:match("^%-%-emit") then
      if emit or (arg ~= "--emit=link,dep-info" and arg ~= "--emit=dep-info,link") then return nil end
      emit=true
    end
    if arg == "-o" then
      if output then return nil end
      output=rust_workspace_path(argv[i+1])
      if not output then return nil end
    elseif arg:match("^%-o.") then return nil end
    if arg:match("%.rs$") and rust_workspace_path(arg) then input=true end
  end
  return test and emit and input and output or nil
end

-- Test executables are hashed with a larger limit than sources (see host.file_receipt).
local RUST_BINARY_LIMIT = 64 * 1024 * 1024
local function rust_same_file(path, prior, limit)
  if type(prior) ~= "table" or prior.unverified or prior.missing or type(prior.sha256) ~= "string" then return false end
  local ok, current=pcall(host.file_receipt,path,true,limit)
  return ok and type(current)=="table" and not current.missing
    and current.sha256==prior.sha256 and current.bytes==prior.bytes
end

local function rust_edited_sources(state)
  if state.source_edit_unverifiable or state.source_edit_receipts_incomplete then return nil end
  local sources={}
  for path in pairs(state.source_edit_receipts or {}) do
    if path:match("%.rs$") then
      if not rust_workspace_path(path) then return nil end
      local ok, receipt=pcall(host.file_receipt,path,true)
      if not ok or type(receipt)~="table" or receipt.missing or receipt.unverified then return nil end
      sources[path]=receipt
    end
  end
  return next(sources) and sources or nil
end

local function rust_build_covers(build, state)
  if type(build)~="table" or not rust_same_file(build.path,build.binary,RUST_BINARY_LIMIT) then return false end
  for path in pairs(state.source_edit_receipts or {}) do
    if path:match("%.rs$") and not (build.sources or {})[path] then return false end
  end
  for path, prior in pairs(build.sources or {}) do
    if not rust_same_file(path,prior) then return false end
  end
  return next(build.sources or {})~=nil
end

local function rust_record_build(state, output, sources, result)
  state.source_rust_test_build=nil
  if not sources or result.exit_code~=0 or result.timed_out or result.truncated or result.outcome_unknown then return end
  local ok, deps=pcall(host.read,output..".d")
  if not ok or type(deps)~="string" or #deps>65536 then return end
  local inputs, dep_inputs
  for line in deps:gmatch("[^\r\n]+") do
    local target, prerequisites=line:match("^([^:]+):%s*(.*)$")
    local path=rust_workspace_path(target)
    if path==output then
      inputs=prerequisites
      break
    elseif path==output..".d" then
      dep_inputs=prerequisites
    end
  end
  inputs=inputs or dep_inputs
  if not inputs or inputs:find("\\",1,true) then return end
  local paths={}
  for path in inputs:gmatch("%S+") do
    local clean=rust_workspace_path(path)
    if not clean then return end
    paths[clean]=true
  end
  for path, prior in pairs(sources) do
    if not paths[rust_workspace_path(path)] or not rust_same_file(path,prior) then return end
  end
  local readable,binary=pcall(host.file_receipt,output,true,RUST_BINARY_LIMIT)
  if not readable or not rust_same_file(output,binary,RUST_BINARY_LIMIT) then return end
  state.source_rust_test_build={path=output,binary=binary,sources=sources}
end

-- Report only bounded test-summary lines, never reinterpret them as an oracle.
local function observed_test_summaries(result)
  if result.truncated or result.outcome_unknown then return nil end
  local lines=h.array({})
  for line in tostring(result.stdout):gmatch("[^\n]+") do
    if line:match("^test result:") then
      if #lines>=16 or #line>256 then return nil end
      lines[#lines+1]=line
    end
  end
  return #lines>0 and lines or nil
end

local function rust_passed_tests(result)
  if result.exit_code~=0 or result.timed_out or result.truncated or result.outcome_unknown then return nil end
  local passed, summaries=nil,0
  for line in tostring(result.stdout):gmatch("[^\n]+") do
    if line:match("^test result:") then
      summaries=summaries+1
      passed=tonumber(line:match("^test result: ok%. (%d+) passed; 0 failed;"))
    end
  end
  return summaries==1 and passed and passed>0 and passed or nil
end

local function accept_rust_test_check(event, state)
  local encoded=type(event.result)=="string" and event.result:match("^exit_code=0 timed_out=false[^\n]*\nrust_test_check=([^\n]+)\n")
  if not encoded then return false end
  local ok, receipt=pcall(h.decode,encoded)
  if not ok or type(receipt)~="table" or not receipt.verified then return false end
  state.source_edit_failed_check=nil
  if type(state.source_edit_extensions)=="table" then
    state.source_edit_extensions.rs=nil
    if next(state.source_edit_extensions)==nil then
      state.source_edit_needs_check=nil
      state.source_edit_extensions=nil
    end
  end
  return true
end

function h.edit_check_parameters(parameters)
  if host.coding_agent and host.allow_exec then
    parameters.check_argv={type="array",items=str,minItems=1,maxItems=128}
    parameters.check_timeout_secs={type="integer",minimum=1,
      maximum=h.config.command_timeout_secs}
  end
  return parameters
end

function h.validate_edit_check(a, paths, allowed)
  assert(not a.check_timeout_secs or a.check_argv,
    "check_timeout_secs requires check_argv")
  if not a.check_argv then return end
  assert(host.coding_agent and host.allow_exec,
    "check_argv requires Full execution authority")
  assert(not allowed or allowed.exec,
    "check_argv requires exec in this agent's tool allowance")
  local extensions={}
  for _,path in ipairs(paths) do
    local extension=type(path)=="string" and path:match("%.([%w]+)$")
    assert(extension,"check_argv requires a recognized source path")
    extensions[extension]=true
  end
  if not source_check_command(h.encode({argv=a.check_argv}),extensions) then
    local names={}
    for extension in pairs(extensions) do names[#names+1]=extension end
    table.sort(names)
    error("check_argv must directly run a recognized check for all edited source types ("
      .. table.concat(names,",") .. "); split edits by language or omit check_argv "
      .. "and run separate direct checks")
  end
  assert(not a.check_timeout_secs or (type(a.check_timeout_secs)=="number"
    and a.check_timeout_secs>=1 and a.check_timeout_secs<=h.config.command_timeout_secs),
    "invalid check timeout")
end

local function capture_source_receipts(state, paths)
  if host.coding_agent and type(paths) == "table" and host.file_receipt then
      local receipts = state.source_edit_receipts or {}
      for _, path in ipairs(paths) do
        local count = 0
        for _ in pairs(receipts) do count = count + 1 end
        if type(path) == "string" and #path <= 512 and (receipts[path] or count < 32) then
          local ok, receipt = pcall(host.file_receipt, path, true)
          receipts[path] = ok and type(receipt) == "table" and receipt or {unverified=true}
        else state.source_edit_receipts_incomplete = true end
      end
      state.source_edit_receipts = receipts
    end
end

function h.run_edit_check(a,ctx,result,paths)
  if not a.check_argv then return result end
  local argv={}
  for index,value in ipairs(a.check_argv) do argv[index]=value end
  local check_args={argv=argv,timeout_secs=a.check_timeout_secs}
  local call_id="embedded-check-"..ctx.state.tool_sequence
  local ok, check=pcall(function()
    local permit,reason=h.before_tool_allowed({name="exec",arguments=check_args,session=ctx.state.id},ctx.state)
    assert(permit,reason)
    h.validate_edit_check({check_argv=check_args.argv,
      check_timeout_secs=check_args.timeout_secs},paths,ctx.allowed)
    local parts={}
    for index=1,math.min(2,#check_args.argv) do
      parts[#parts+1]=h.utf8_prefix(check_args.argv[index],80)
    end
    h.emit(ctx.state,{type="tool_start",name="exec",call_id=call_id,embedded=true,
      display=h.utf8_prefix(table.concat(parts," "),160)})
    capture_source_receipts(ctx.state, paths)
    return (h.tools.exec.run_argv or h.tools.exec.run)(check_args, ctx)
  end)
  if ok then
    local limit=math.max(128,math.floor((h.config.tool_output_bytes-512)/8))
    result.check_result=h.truncate(check,limit)
    if #check>limit then
      local key="artifact-"..ctx.state.id.."-check-"..ctx.state.tool_sequence
      local saved=pcall(host.save,key,{content=check,total_bytes=#check})
      if saved then result.check_output_artifact=key
      else result.check_output_truncated=true end
    end
  else
    result.check_result="error: "..h.truncate(tostring(check),256)
  end
  result.check_error=not ok
  h.emit(ctx.state,{type="tool_end",name="exec",call_id=call_id,embedded=true,
    arguments=h.encode(check_args),result=result.check_result,is_error=not ok})
  return result
end

local function node_checked_path(arguments)
  local ok, args = pcall(h.decode, arguments)
  local argv = ok and h.exec_argv(args)
  if type(argv) ~= "table" then return nil end
  if h.argv_name(argv) ~= "node"
    or (argv[2] ~= "--check" and argv[2] ~= "-c")
    or #argv ~= 3 or type(argv[3]) ~= "string" then return nil end
  return argv[3]
end

-- Full checks Lua syntax immediately after a direct edit, without spending an
-- additional model request. A failed check never rolls back the source edit.
function h.post_edit_lua_syntax(path, written_content)
  if not host.coding_agent or type(path) ~= "string" or not path:match("%.lua$") then return nil end
  local expected
  if type(written_content) == "string" and #written_content <= 524288 then
    local digest_ok, digest = pcall(host.text_sha256, written_content)
    if digest_ok then expected = digest end
  end
  local ok, receipt = pcall(host.lua_syntax, path)
  if ok and type(receipt) == "table" then
    if expected and receipt.sha256 == expected then return receipt end
    return {path=path,syntax="unbound",bytes=receipt.bytes}
  end
  if ok then
    return {path=path,syntax="unbound"}
  end
  return {path=path,syntax="invalid",error=h.truncate(tostring(receipt),256)}
end

local function accept_lua_check(state, receipt)
  if type(receipt) == "table" and type(receipt.path) == "string"
    and receipt.path:match("%.lua$") and receipt.syntax == "valid"
    and type(state.source_edit_receipts) == "table" and state.source_edit_receipts[receipt.path] then
    state.source_edit_lua_paths = state.source_edit_lua_paths or {}
    state.source_edit_lua_paths[receipt.path] = true
    state.source_edit_extensions = state.source_edit_extensions or {}
    state.source_edit_extensions.lua = true
  end
  if type(receipt) ~= "table" or state.source_edit_unverifiable
    or type(state.source_edit_lua_paths) ~= "table"
    or not state.source_edit_lua_paths[receipt.path]
    or receipt.syntax ~= "valid" or type(receipt.sha256) ~= "string" then return false end
  if host.file_receipt then
    local ok, current = pcall(host.file_receipt, receipt.path, false)
    if not ok or type(current) ~= "table" or current.sha256 ~= receipt.sha256 then return false end
    state.source_edit_receipts = state.source_edit_receipts or {}
    state.source_edit_receipts[receipt.path] = current
    state.source_lua_checks = state.source_lua_checks or {}
    state.source_lua_checks[receipt.path] = {sha256=receipt.sha256, bytes=current.bytes,
      tool_sequence=state.tool_sequence, syntax="valid"}
  end
  state.source_edit_lua_paths[receipt.path] = nil
  if next(state.source_edit_lua_paths) == nil then
    state.source_edit_extensions.lua = nil
    if next(state.source_edit_extensions) == nil then
      state.source_edit_needs_check = nil
      state.source_edit_extensions = nil
      state.source_edit_node_paths = nil
    end
  end
  return true
end

-- A successful recognized check covering some, but not all, edited non-Lua
-- families clears just those families. Returns true when it changed state
-- and families remain; full coverage falls through to the existing path.
local function partial_family_check(state, arguments)
  if type(state.source_edit_extensions) ~= "table" or state.source_edit_unverifiable then return false end
  local ok, args = pcall(h.decode, arguments)
  local argv = ok and h.exec_argv(args)
  if type(argv) ~= "table" then return false end
  if not source_check_command(arguments, nil) then return false end
  local families = source_check_families(argv)
  if not families then return false end
  local cleared, remaining = false, false
  for extension in pairs(state.source_edit_extensions) do
    if extension ~= "lua" then
      if families[extension] then cleared = true else remaining = true end
    end
  end
  if not (cleared and remaining) then return false end
  for extension in pairs(families) do
    if extension ~= "lua" then state.source_edit_extensions[extension] = nil end
  end
  return true
end

-- Every replacement must be unchanged: a mixed batch still contains an
-- unapplied intent. edit rejects these before reading/writing file contents.
-- This exemption never clears a failure from an earlier intended edit.
local function unchanged_edit_request(event)
  if event.name ~= "edit" then return false end
  local ok, args = pcall(h.decode, event.arguments)
  if not ok or type(args) ~= "table" or type(args.path) ~= "string" then return false end
  local function same(item)
    return type(item) == "table" and type(item.old) == "string" and #item.old > 0
      and type(item.new) == "string" and item.old == item.new
  end
  if not same(args) then return false end
  if args.additional ~= nil then
    if type(args.additional) ~= "table" or #args.additional > 15 then return false end
    local count = 0
    for index, item in pairs(args.additional) do
      if math.type(index) ~= "integer" or index < 1 or index > #args.additional
        or not same(item) then return false end
      count = count + 1
    end
    if count ~= #args.additional then return false end
  end
  return true
end

local function source_gate_tool_end(event, state)
  if event.embedded or event.deferred then return end
  if not host.coding_agent or host.task_mode or (state.depth or 0) ~= 0 then return end
  if event.name == "write" or event.name == "edit" or event.name == "edit_many"
    or event.name == "apply_patch" then
    local ok, arguments = pcall(h.decode, event.arguments)
    local paths = {}
    if ok and type(arguments) == "table" then
      if event.name == "edit_many" then
        for _, change in ipairs(arguments.changes or {}) do
          if type(change.path) == "string" then paths[#paths+1] = change.path end
        end
      elseif type(arguments.path) == "string" then
        paths[1] = arguments.path
      end
    end
    if event.is_error and not unchanged_edit_request(event) then
      state.source_edit_failed_call = true
      local failed = state.source_edit_failed_paths or {}
      if #paths == 0 then failed["<unknown>"] = true end
      for _, failed_path in ipairs(paths) do failed[failed_path] = true end
      state.source_edit_failed_paths = failed
      h.save(state)
    elseif h.direct_change(event) and state.source_edit_failed_call then
      -- Rejected document/data edits are tracked too; an applied edit of each
      -- failed path can repair its rejection regardless of source classification.
      -- The normal source check gate still requires verification afterward.
      local failed = state.source_edit_failed_paths or {}
      if event.name == "edit_many" then
        local decoded, result = pcall(h.decode, event.result)
        paths = decoded and type(result) == "table" and result.changed_paths or {}
      end
      for _, changed_path in ipairs(paths) do failed[changed_path] = nil end
      if next(failed) == nil then
        state.source_edit_failed_call = nil
        state.source_edit_failed_paths = nil
      end
      h.save(state)
    end
  end
  if event.name == "exec" and state.source_edit_needs_explicit_finish
    and source_check_command(event.arguments, state.source_edit_extensions) then
    if event.is_error or type(event.result) ~= "string"
      or not event.result:match("^exit_code=0 timed_out=false") then
      state.source_edit_failed_check = true
    else
      state.source_edit_failed_check = nil
    end
    h.save(state)
  end
  if direct_source_change(event) then
    if not state.source_edit_needs_check then state.source_edit_extensions = {} end
    state.source_edit_needs_explicit_finish = true
    state.source_edit_needs_check = true
    local paths
    if event.name == "write" or event.name == "edit" or event.name == "apply_patch" then
      local ok, arguments = pcall(h.decode, event.arguments)
      if ok and type(arguments) == "table" then paths = {arguments.path} end
    elseif event.name == "edit_many" then
      local ok, result = pcall(h.decode, event.result)
      if ok and type(result) == "table" and not result.uncertain_path
        and not result.effects_may_have_occurred then
        paths = result.changed_paths
      end
    elseif event.name == "exec" then
      paths = observed_changed_paths(event, source_path)
    end
    capture_source_receipts(state, paths)
    if type(paths) == "table" and #paths > 0 and state.source_edit_extensions then
      for _, path in ipairs(paths) do
        local extension = type(path) == "string" and path:match("%.([%w]+)$")
        if extension then state.source_edit_extensions[extension] = true
        else state.source_edit_extensions = nil; break end
      end
    else
      state.source_edit_extensions = nil
    end
    local only_js = type(state.source_edit_extensions) == "table"
      and state.source_edit_extensions.js
    if only_js then
      for extension in pairs(state.source_edit_extensions) do
        if extension ~= "js" then only_js = false; break end
      end
    end
    if type(paths) == "table" and #paths > 0 and only_js then
      local pending = state.source_edit_node_paths or {}
      for _, path in ipairs(paths) do pending[path] = true end
      state.source_edit_node_paths = pending
    else
      state.source_edit_node_paths = nil
    end
    if type(paths) == "table" and #paths > 0 and not state.source_edit_unverifiable then
      local pending = state.source_edit_lua_paths or {}
      for _, path in ipairs(paths) do
        if type(path) == "string" and path:match("%.lua$") then pending[path] = true end
      end
      state.source_edit_lua_paths = pending
    else
      -- A later known Lua edit must not erase an earlier unchecked Rust,
      -- unknown-command or uncertain multi-file edit.
      state.source_edit_unverifiable = true
      state.source_edit_lua_paths = nil
    end
    local ok, result = pcall(h.decode, event.result)
    -- Core's edit and write wrappers return text; they hand their syntax receipt here.
    local receipts = h.core_edit_receipts
    h.core_edit_receipts = nil
    if type(receipts) == "table" then
      for _, receipt in ipairs(receipts) do accept_lua_check(state, receipt) end
    end
    if ok and type(result) == "table" then
      if result.post_edit_lua_syntax then accept_lua_check(state,result.post_edit_lua_syntax) end
      if type(result.post_edit_lua_syntax_many) == "table" then
        for _, receipt in ipairs(result.post_edit_lua_syntax_many) do
          accept_lua_check(state,receipt)
        end
      end
    end
    h.save(state)
    if ok and type(result) == "table"
      and type(result.check_result) == "string" then
      local parsed, arguments = pcall(h.decode, event.arguments)
      if parsed and type(arguments) == "table" and type(arguments.check_argv) == "table" then
        source_gate_tool_end({name="exec",arguments=h.encode({argv=arguments.check_argv}),
          result=result.check_result,is_error=result.check_error == true}, state)
      end
    end
  elseif event.name == "lua_syntax"
    and not event.is_error and type(event.result) == "string" then
    local ok, receipt = pcall(h.decode, event.result)
    if ok and accept_lua_check(state,receipt) then h.save(state) end
  elseif event.name == "lua_syntax_many"
    and not event.is_error and type(event.result) == "string" then
    local ok, receipts = pcall(h.decode, event.result)
    if ok and type(receipts) == "table" then
      local changed=false
      for _, receipt in ipairs(receipts) do
        changed=accept_lua_check(state,receipt) or changed
      end
      if changed then h.save(state) end
    end
  elseif event.name == "exec" and state.source_edit_needs_check
    and not event.is_error and type(event.result) == "string"
    and event.result:match("^exit_code=0 timed_out=false") then
    local checked_path = node_checked_path(event.arguments)
    if accept_rust_test_check(event,state) then
      h.save(state)
    elseif checked_path and type(state.source_edit_node_paths) == "table"
      and state.source_edit_node_paths[checked_path] then
      state.source_edit_node_paths[checked_path] = nil
      if next(state.source_edit_node_paths) == nil then
        state.source_edit_needs_check = nil
        state.source_edit_lua_paths = nil
        state.source_edit_unverifiable = nil
        state.source_edit_extensions = nil
        state.source_edit_node_paths = nil
      end
      h.save(state)
    elseif partial_family_check(state, event.arguments) then
      h.save(state)
    elseif source_check_command(event.arguments, state.source_edit_extensions)
      and (state.source_edit_unverifiable or type(state.source_edit_extensions) ~= "table"
        or next(state.source_edit_extensions) ~= nil) then
      -- A broad direct check can cover the edited language family, but this
      -- remains an observation rather than proof of behavioral coverage.
      if type(state.source_edit_extensions) == "table" and not state.source_edit_unverifiable then
        for extension in pairs(state.source_edit_extensions) do
          if extension ~= "lua" then state.source_edit_extensions[extension] = nil end
        end
        if next(state.source_edit_extensions) == nil then
          state.source_edit_needs_check = nil
          state.source_edit_lua_paths = nil
          state.source_edit_extensions = nil
          state.source_edit_node_paths = nil
        end
      else
        state.source_edit_needs_check = nil
        state.source_edit_lua_paths = nil
        state.source_edit_unverifiable = nil
        state.source_edit_extensions = nil
        state.source_edit_node_paths = nil
      end
      h.save(state)
    end
  end
end
h.on("tool_end", source_gate_tool_end)

h.on("before_finish", function(state)
  if h.policy and h.policy.verify == false then return end
  if host.coding_agent and (state.source_edit_receipts_incomplete or state.source_check_binding_failed) then
    state.source_edit_needs_check = true
  end
  if host.coding_agent and type(state.source_edit_receipts) == "table" then
    for path, saved in pairs(state.source_edit_receipts) do
      local ok, current = pcall(host.file_receipt, path, true)
      if not ok or type(current) ~= "table" or saved.unverified
        or current.sha256 ~= saved.sha256 or current.bytes ~= saved.bytes
        or current.missing ~= saved.missing then
        state.source_edit_hash_mismatch = true
        state.source_edit_needs_check = true
        if path:match("%.lua$") then
          state.source_edit_lua_paths = state.source_edit_lua_paths or {}
          state.source_edit_lua_paths[path] = true
          state.source_edit_extensions = state.source_edit_extensions or {}
          state.source_edit_extensions.lua = true
        end
      end
    end
  end
end)

-- An existing test file (tracked in Git) whose content changed in this run.
local function existing_test_path(path)
  return path:match("^tests?/") or path:match("/tests?/") or path:match("_test%.%w+$")
    or path:match("%.test%.%w+$") or path:match("%.spec%.%w+$") or path:match("^test_[^/]*$")
    or path:match("/test_[^/]*$")
end

-- Once per file and kind: tracked files still differing from Git that a command changed without
-- naming them, and existing test files changed in place. Both were seen with Claude models: a
-- project-wide formatter rewrote a protected test file, and a model appended its own test to
-- a test file the task said to keep. Restoring a file and then formatting again rewrote it a
-- second time, so a file raised before is raised again when its content changed since, at most
-- twice per file and kind.
local function fresh(raised, key, stamp)
  local seen = raised[key]
  return type(seen) ~= "table" or (seen.count < 2 and seen.stamp ~= stamp)
end

h.on("before_finish", function(state)
  if not host.tracked_changes or not host.coding_agent or host.task_mode then return end
  local ok, now = pcall(host.tracked_changes)
  if not ok or type(now) ~= "table" or not next(now) then return end
  local raised = type(state.tracked_raised) == "table" and state.tracked_raised or {}
  local unnamed, tests = {}, {}
  for path in pairs(type(state.unnamed_rewrites) == "table" and state.unnamed_rewrites or {}) do
    if now[path] ~= nil and fresh(raised, "u:" .. path, now[path]) then unnamed[#unnamed+1] = path end
  end
  for path in pairs(now) do
    if existing_test_path(path) and not (state.unnamed_rewrites or {})[path] and fresh(raised, "t:" .. path, now[path]) then
      tests[#tests+1] = path
    end
  end
  if #unnamed == 0 and #tests == 0 then return end
  table.sort(unnamed); table.sort(tests)
  local function mark(key, stamp)
    local seen = type(raised[key]) == "table" and raised[key] or {count = 0}
    raised[key] = {count = seen.count + 1, stamp = stamp}
  end
  for _, path in ipairs(unnamed) do mark("u:" .. path, now[path]) end
  for _, path in ipairs(tests) do mark("t:" .. path, now[path]) end
  state.tracked_raised = raised
  local parts = {}
  if #unnamed > 0 then
    parts[#parts+1] = "A command changed tracked files it did not name, and they still differ from Git: "
      .. table.concat(unnamed, ", ", 1, math.min(#unnamed, 8)) .. "."
  end
  if #tests > 0 then
    parts[#parts+1] = "Existing test files differ from Git: " .. table.concat(tests, ", ", 1, math.min(#tests, 8))
      .. ". New tests usually belong in a new file."
  end
  return table.concat(parts, " ") .. " If the task did not ask for these changes, restore them"
    .. " (git checkout -- PATH) and rerun the checks; otherwise finish again."
end)

h.on("before_finish", function(state)
  if (not h.policy or h.policy.verify ~= false) and host.coding_agent and not host.task_mode and (state.depth or 0) == 0
    and not state.finish_status
    and (state.source_edit_failed_call or (state.source_edit_needs_explicit_finish
      and (not state.finish_explicit or state.source_edit_needs_check
        or state.source_edit_failed_check))) then
    -- A plain reply after a code edit has no structured completion claim.
    -- An explicit finish without any command after its last source edit also
    -- cannot be reported as a verified success.
    state.finish_status = "partial"
  end
end)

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
  name = "read", description = "Read UTF-8 text with optional 1-based line range using a bounded scan. Skipped lines and unread suffixes are not validated. An oversized first line returns a byte page. Continue with 0-based byte_offset and next_byte_offset; do not combine byte_offset with line ranges. Byte pages read a bounded window of the current file and validate sampled UTF-8, not a snapshot or the unread file. Offsets inside UTF-8 characters advance to the next boundary.",
  parameters = h.object({ path = path, start_line = { type = "integer", minimum = 1 },
    end_line = { type = "integer", minimum = 1 },
    byte_offset = { type = "integer", minimum = 0 } }, { "path" }),
  run = function(a, ctx)
    assert(a.byte_offset == nil or (a.start_line == nil and a.end_line == nil), "byte_offset cannot be combined with line ranges")
    if a.byte_offset ~= nil then return read_page(a.path, a.byte_offset) end
    -- An image is shown to the model: the host attaches the file named by the marker when it sends.
    if type(host.attach_images) == "string" and host.attach_images ~= "" and a.start_line == nil and a.end_line == nil
      and (a.path:lower():match("%.png$") or a.path:lower():match("%.jpe?g$") or a.path:lower():match("%.gif$") or a.path:lower():match("%.webp$")) then
      local ok, receipt = pcall(host.file_receipt, a.path, false)
      if not ok then error(tostring(receipt):match("^[^\n]*")) end
      return "Image " .. a.path .. " is attached to this result.\n[[hrns-image:" .. host.attach_images .. ":" .. a.path .. "]]"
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

if host.coding_agent then
  h.tool {
    name = "source_receipt",
    description = "Return the complete bounded workspace file's byte count and SHA-256 for a guarded write, edit or edit_many. This is a current-file observation, not a lock or snapshot; the guarded operation checks the hash again before writing.",
    parameters = h.object({path={type="string",maxLength=512}}, {"path"}),
    run = function(a) return host.file_receipt(a.path,false) end,
  }
  h.tool {
    name = "lua_syntax",
    description = "Compile one bounded workspace Lua file with the bundled Lua parser without executing it. Returns the SHA-256 of the exact checked bytes. A successful syntax check does not establish runtime behavior; run relevant behavior checks before claiming them.",
    parameters = h.object({path={type="string",maxLength=512}}, {"path"}),
    run = function(a) return host.lua_syntax(a.path) end,
  }
  h.tool {
    name = "lua_syntax_many",
    description = "Compile 1-8 distinct confined Lua files in one call with the bundled parser, without executing them. Returns ordered rows with path, syntax, byte count and SHA-256 of exact checked bytes. A failed file has a bounded error row without hiding later files. Rejects duplicate or non-Lua paths before checking any file. Syntax success does not establish runtime behavior.",
    parameters = h.object({paths={type="array",minItems=1,maxItems=8,
      items={type="string",maxLength=512}}}, {"paths"}),
    run = function(a)
      assert(#a.paths>=1 and #a.paths<=8,"lua_syntax_many requires 1..8 paths")
      local seen={}
      for _, path in ipairs(a.paths) do
        assert(type(path)=="string" and path:match("%.lua$"),
          "lua_syntax_many requires Lua paths")
        assert(not seen[path],"lua_syntax_many paths must be distinct")
        seen[path]=true
      end
      local rows=h.array({})
      for _, path in ipairs(a.paths) do
        local ok, receipt=pcall(host.lua_syntax,path)
        if ok and type(receipt)=="table" then
          rows[#rows+1]=receipt
        else
          rows[#rows+1]={path=path,error=h.truncate(tostring(receipt),256)}
        end
      end
      return rows
    end,
  }
end

if not host.read_only then
  local write_parameters = { path = path, content = str }
  if host.coding_agent then
    write_parameters.expected_sha256 = { type = "string",
      description = "Optional SHA-256 of complete existing file bytes from a content-bearing read_many row or source_receipt: exactly 64 lower-case hex characters. Missing files or mismatches refuse the write." }
  end
  h.edit_check_parameters(write_parameters)
  h.tool {
    name = "write", description = "Atomically create or replace a UTF-8 file. Inspect existing files first. In Full, a Lua file receives a post-write syntax check; behavior still needs verification. With Full execution authority, optional check_argv runs a recognized direct build/test after a successful write in the same tool call.",
    parameters = h.object(write_parameters, { "path", "content" }),
    run = function(a,ctx)
      h.validate_edit_check(a,{a.path},ctx and ctx.allowed)
      host.write(a.path, a.content, a.expected_sha256,
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil)
      return h.run_edit_check(a,ctx,{ written = a.path, bytes = #a.content,
        post_edit_lua_syntax = h.post_edit_lua_syntax(a.path,a.content) },{a.path})
    end,
  }
  local edit_parameters={path=path,old=str,new=str}
  local edit_description="Replace exactly one literal occurrence; fails if missing, ambiguous, or replacement is unchanged."
  if host.coding_agent then
    edit_parameters.expected_sha256 = { type = "string",
      description = "Optional SHA-256 of complete original source bytes: exactly 64 lowercase hex characters. A mismatch refuses the edit." }
    edit_parameters.at_line={type="integer",minimum=1}
    edit_parameters.additional={type="array",items=h.object({old=str,new=str,
      at_line={type="integer",minimum=1}},{"old","new"}),maxItems=15}
    edit_description="Replace one or more literal occurrences in one UTF-8 file. old/new is the first replacement; optional additional holds up to 15 more. By default each old string must match exactly once. For a repeated literal, set at_line to its exact starting line from read_many to select only that occurrence; a second match on that line still fails. Optional expected_sha256 from a content-bearing read_many row or source_receipt guards the original bytes. Replacements must not overlap. Validate every replacement before one atomic file write; missing, ambiguous, unchanged or overlapping replacements leave the file untouched. A Lua file receives a post-write syntax check; behavior still needs verification."
    if host.allow_exec then
      h.edit_check_parameters(edit_parameters)
      edit_description=edit_description .. " Optional check_argv runs a direct recognized build/test command immediately after a successful edit in the same tool call; its result is returned with the edit. Use this when the check is known and a later model response may be unavailable. Failed edits never run it."
    end
  end
  h.tool {
    name = "edit", description = edit_description,
    parameters = h.object(edit_parameters,{"path","old","new"}),
    run = function(a,ctx)
      h.validate_edit_check(a,{a.path},ctx and ctx.allowed)
      local edits = {{old=a.old,new=a.new,at_line=a.at_line}}
      for _, item in ipairs(a.additional or {}) do table.insert(edits,item) end
      assert(#edits<=16,"too many replacements")
      for index, item in ipairs(edits) do
        assert(#item.old > 0, "old text cannot be empty")
        assert(item.old ~= item.new, "replacement equals old text; no change made (replacement #"
          .. index .. "). Remove it or supply different replacement text.")
      end
      local content = host.read(a.path)
      local expected = host.coding_agent and a.expected_sha256 or nil
      if expected~=nil then
        assert(type(expected)=="string" and #expected==64 and expected:match("^[0-9a-f]+$"),
          "expected_sha256 must be exactly 64 lowercase hex characters")
        assert(host.text_sha256(content)==expected,"expected_sha256 mismatch in "..a.path)
      end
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
      host.write(a.path, updated, expected,
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil)
      local result = { edited = a.path, bytes = #updated, changed = true, replacements = #edits,
        post_edit_lua_syntax = h.post_edit_lua_syntax(a.path,updated) }
      return h.run_edit_check(a,ctx,result,{a.path})
    end,
  }
  if host.coding_agent then
    h.tool {
      name = "edit_many",
      description = "Apply 2-8 exact literal replacements to UTF-8 workspace files. Repeated paths are allowed: every match and at_line refers to the original file; same-file ranges must not overlap. Write each path once. Each old must match exactly once unless at_line selects its 1-based starting line; multiple matches on that line still fail. Optional expected_sha256 comes from a content-bearing read_many row or source_receipt. Validate every path, selected match and supplied hash of complete original bytes before any write, then recheck each supplied hash at its write. Validation failure changes nothing. Writes are atomic per file, not as a group; a later I/O error returns applied paths and an uncertain failed path. Successful Lua writes receive syntax checks. With Full execution authority, optional check_argv runs a recognized direct build/test only after every write succeeds; partial batches never run it.",
      parameters = h.object(h.edit_check_parameters({changes={type="array",minItems=2,maxItems=8,items=h.object({
        path={type="string",maxLength=512},old={type="string",maxLength=16384},new={type="string",maxLength=16384},
        at_line={type="integer",minimum=1},
        expected_sha256={type="string",minLength=64,maxLength=64,pattern="^[0-9a-f]+$"}},
        {"path","old","new"})}}), {"changes"}),
      run = function(a,ctx)
        assert(#a.changes >= 2 and #a.changes <= 8,"edit_many requires 2..8 changes")
        local paths={}
        for _,change in ipairs(a.changes) do paths[#paths+1]=change.path end
        h.validate_edit_check(a,paths,ctx and ctx.allowed)
        local seen,prepared,total = {},{},0
        for _,change in ipairs(a.changes) do
          assert(#change.old>0,"old text cannot be empty")
          assert(change.old~=change.new,"replacement equals old text; no change made")
          local item=seen[change.path]
          if not item then
            local content=host.read(change.path)
            total=total+#content
            assert(total<=524288,"edit_many source bytes exceed 512 KiB")
            item={path=change.path,original=content,ranges={}}
            seen[change.path]=item;prepared[#prepared+1]=item
          end
          local content=item.original
          if change.expected_sha256~=nil then
            local expected=change.expected_sha256
            assert(type(expected)=="string" and #expected==64 and expected:match("^[0-9a-f]+$"),
              "expected_sha256 must be exactly 64 lowercase hex characters")
            assert(host.text_sha256(content)==expected,"expected_sha256 mismatch in "..change.path)
            item.expected_sha256=expected
          end
          local first,last=content:find(change.old,1,true)
          assert(first,"old text not found in "..change.path)
          if change.at_line~=nil then
            assert(type(change.at_line)=="number" and change.at_line>=1 and change.at_line%1==0,
              "at_line must be a positive integer")
            local selected_first,selected_last
            local scanned_to,line=1,1
            repeat
              while true do
                local newline=content:find("\n",scanned_to,true)
                if not newline or newline>=first then break end
                line,scanned_to=line+1,newline+1
              end
              if line==change.at_line then
                assert(not selected_first,"old text is ambiguous on selected line in "..change.path)
                selected_first,selected_last=first,last
              end
              first,last=content:find(change.old,last+1,true)
            until not first
            assert(selected_first,"old text not found at selected line in "..change.path)
            first,last=selected_first,selected_last
          else
            assert(not content:find(change.old,last+1,true),"old text is ambiguous in "..change.path)
          end
          item.ranges[#item.ranges+1]={first=first,last=last,new=change.new}
        end
        for _,item in ipairs(prepared) do
          table.sort(item.ranges,function(left,right)return left.first<right.first end)
          for i=2,#item.ranges do
            assert(item.ranges[i].first>item.ranges[i-1].last,"replacement ranges overlap in "..item.path)
          end
          local updated=item.original
          for i=#item.ranges,1,-1 do
            local range=item.ranges[i]
            updated=updated:sub(1,range.first-1)..range.new..updated:sub(range.last+1)
          end
          assert(updated~=item.original,"combined replacements equal original in "..item.path)
          item.content=updated;item.original=nil;item.ranges=nil
        end
        local changed=h.array({})
        for _,item in ipairs(prepared) do
          local ok,failure=pcall(host.write,item.path,item.content,item.expected_sha256)
          if not ok then
            return {status="partial",changed_paths=changed,uncertain_path=item.path,
              effects_may_have_occurred=true,error=h.truncate(tostring(failure),512)}
          end
          changed[#changed+1]=item.path
        end
        local checks=h.array({})
        for _,item in ipairs(prepared) do
          local receipt=h.post_edit_lua_syntax(item.path,item.content)
          if receipt then checks[#checks+1]=receipt end
        end
        return h.run_edit_check(a,ctx,{status="completed",changed_paths=changed,files=#changed,
          post_edit_lua_syntax_many=checks},paths)
      end,
    }
  end
end

if host.allow_exec or host.core_exec_schema then
  local description = "Run argv in workspace; use ['sh','-c',command] for shell syntax. Bounded output and timeout."
    .. " Local execution uses an OS workspace boundary: parent private state, direct network and hardlinks are unavailable. "
    .. "HOME/tmp are per-command scratch; keep persistent task outputs in the workspace."
  if host.authority and host.authority().access == "full" then
    description = "Run argv as the current user from the workspace, with normal HOME, environment and network. "
      .. "Output and time are bounded; background processes stop when this instruction ends."
  end
  if host.external_exec then
    description = "Submit argv to the configured external execution service. Bounded output and timeout. "
      .. "The service can implement documented commands without a corresponding workspace executable. "
      .. "Invoke service-documented argv directly: local command lookup does not establish service availability. "
      .. "Use ['sh','-c',command] only to request shell syntax from the service, not to call a service command directly."
  end
  if host.exec_image then
    description = "Run argv in the explicit parent-selected Docker image "..host.exec_image
      .." with no network, a read-only container root and a writable /workspace. Parent private state is masked. "
      .."Commands and toolchains belong to the image; host command lookup does not establish availability. Bounded output and timeout."
  end
  description = description .. " For code changes, distinguish compilation from behavior checks. "
    .. "Never leave diagnostic logs or scratch files in the workspace: large output is saved for result_read, "
    .. "and any temporary file belongs under $TMPDIR. "
    .. "If the normal test runner is absent, use the available toolchain and documented entry point for a small focused behavior check; avoid unrelated project scaffolding."
  local exec_parameters = { argv = { type = "array", items = str, maxItems = 128 },
    timeout_secs = { type = "integer", minimum = 1,
      maximum = h.config.command_timeout_secs,
      description = "Seconds, 1.."..h.config.command_timeout_secs.."; omit to use the configured timeout." } }
  if host.coding_agent then
    exec_parameters.observe_paths = { type = "array", items = {type="string",maxLength=512}, maxItems = 8 }
    description = description .. " Optional observe_paths hashes up to eight declared workspace files before and after the command. "
      .. "The receipt distinguishes created, removed, changed or same bytes, confirmed absence, and unverified reads; it says nothing about other paths or transient effects. "
      .. "Use it when a command may edit known source files, then run focused checks. "
      .. "For source and documentation inspection, prefer read_many with precise line ranges. "
      .. "Select relevant sections before printing. For an omitted middle, use the supplied result_read offset."
    description = description .. " For standalone Rust tests, directly run rustc --test SOURCE -Cstrip=symbols --emit=link,dep-info -o .hrns-test-bin, "
      .. "then directly run ./.hrns-test-bin. Keep these two build artifacts in the workspace across calls and remove them after checking. "
      .. "A successful nonempty libtest run is recognized only when the generated "
      .. "dependency list covers edited Rust files and their bytes and the binary stay unchanged. Shell wrappers remain unverified."
  end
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
  h.tool {
    name = "exec", description = description,
    parameters = h.object(exec_parameters, { "argv" }),
    run = function(a, ctx)
      -- Polling a background job with long sleeps once cost a child 15 minutes.
      local script = host.coding_agent and a.argv[1] == "sh" and a.argv[2] == "-c" and a.argv[3] or ""
      local nap = tonumber(script:match("sleep%s+(%d+)"))
      assert(not host.coding_agent or not host.task_mode or not nap or nap <= 30, "Do not wait with long sleeps. Run the command in the foreground with a longer "
        .. "timeout_secs, narrowing it to the tests that matter if it would take too long.")
      local check_before
      local words = h.exec_argv(a) or a.argv
      if ctx and host.coding_agent and type(ctx.state.source_edit_receipts) == "table" then
        local extensions = {}
        for path in pairs(ctx.state.source_edit_receipts) do
          local extension = path:match("%.([%w]+)$")
          if extension then extensions[extension] = true end
        end
        local checked_node = node_checked_path(h.encode({argv=words}))
        if source_check_command(h.encode({argv=words}), extensions)
          or (checked_node and ctx.state.source_edit_receipts[checked_node]) then
          check_before = {}
          for path in pairs(ctx.state.source_edit_receipts) do
            if not checked_node or path == checked_node then
            local ok, receipt = pcall(host.file_receipt, path, true)
            check_before[path] = ok and receipt or {unverified=true}
            end
          end
        end
      end
      local paths, before = a.observe_paths or {}, {}
      assert(#paths <= 8, "too many observed paths")
      if a.observe_paths then
        assert(host.coding_agent, "observed paths require Full")
        local seen, path_bytes = {}, 0
        for _, item in ipairs(paths) do
          assert(type(item) == "string" and #item > 0 and #item <= 512 and not seen[item],
            "observed paths must be distinct bounded strings")
          path_bytes = path_bytes + #item
          assert(path_bytes <= 2048, "observed path names exceed limit")
          seen[item] = true
          local ok, receipt = pcall(host.file_receipt, item, true)
          before[item] = ok and receipt or false
        end
      end
      local rust_output, rust_sources, rust_build, rust_running
      if ctx and host.coding_agent then
        rust_output=rust_test_output(words)
        if rust_output then rust_sources=rust_edited_sources(ctx.state) end
        rust_build=ctx.state.source_rust_test_build
        rust_running=type(rust_build)=="table" and rust_workspace_path(words[1])==rust_build.path
        if rust_running and not rust_build_covers(rust_build,ctx.state) then
          ctx.state.source_check_binding_failed=true
          rust_build=nil
        end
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
      local rust_check
      if rust_output then rust_record_build(ctx.state,rust_output,rust_sources,result) end
      if rust_running then
        local passed=rust_passed_tests(result)
        local verified=rust_build~=nil and passed~=nil and rust_build_covers(rust_build,ctx.state)
          and not ctx.state.source_edit_unverifiable and not ctx.state.source_edit_receipts_incomplete
        ctx.state.source_check_binding_failed=not verified
        rust_check={verified=verified,passed=passed or 0}
        if not verified then
          ctx.state.source_edit_needs_check=true
          ctx.state.source_edit_extensions=ctx.state.source_edit_extensions or {}
          ctx.state.source_edit_extensions.rs=true
        end
        if verified then
          for path,receipt in pairs(rust_build.sources) do ctx.state.source_edit_receipts[path]=receipt end
          ctx.state.source_check_receipt={argv=a.argv,paths=rust_build.sources,
            binary=rust_build.binary,tool_sequence=ctx.state.tool_sequence,exit_code=0,
            output_complete=not result.truncated,test_summaries=observed_test_summaries(result)}
        end
      end
      -- Pre-existing failures (for example sandbox denials) must not hide the
      -- outcome of an edit. Remember the first failing set of each command
      -- before any edit; afterwards the same command may show only those.
      local baseline_ok, baseline_count = false, 0
      if ctx and host.coding_agent and result.exit_code ~= 0 and not result.timed_out
        and not result.truncated then
        local failed = failed_test_names(result.stdout)
        local key = h.encode(a.argv)
        local edited = type(ctx.state.source_edit_receipts) == "table" and next(ctx.state.source_edit_receipts) ~= nil
        if failed and not edited then
          ctx.state.check_baselines = ctx.state.check_baselines or {}
          ctx.state.check_baselines[key] = ctx.state.check_baselines[key] or failed
        elseif failed and type(ctx.state.check_baselines) == "table" and ctx.state.check_baselines[key] then
          baseline_ok = true
          for name in pairs(failed) do
            baseline_count = baseline_count + 1
            if not ctx.state.check_baselines[key][name] then baseline_ok = false end
          end
        end
      end
      if check_before then
        local verified = result.exit_code == 0 and not result.timed_out
        for path, prior in pairs(check_before) do
          local ok, after = pcall(host.file_receipt, path, true)
          if not ok or type(after) ~= "table" or prior.unverified
            or prior.sha256 ~= after.sha256 or prior.bytes ~= after.bytes
            or prior.missing ~= after.missing then verified = false end
        end
        ctx.state.source_check_binding_failed = not verified
        if verified then
          for path, receipt in pairs(check_before) do ctx.state.source_edit_receipts[path] = receipt end
          ctx.state.source_check_receipt = {argv=a.argv, paths=check_before,
            tool_sequence=ctx.state.tool_sequence, exit_code=0,
            output_complete=not result.truncated,test_summaries=observed_test_summaries(result)}
        end
      end
      local observations
      if a.observe_paths then
        observations = h.array({})
        for _, item in ipairs(paths) do
          local ok, after = pcall(host.file_receipt, item, true)
          local prior = before[item]
          local status="unverified"
          if prior and ok then
            if prior.missing and after.missing then status="same_absence"
            elseif prior.missing then status="created_bytes"
            elseif after.missing then status="removed_bytes"
            elseif prior.sha256 ~= after.sha256 or prior.bytes ~= after.bytes then status="changed_bytes"
            else status="same_bytes" end
          end
          table.insert(observations, {path=item,status=status,
            before=prior or nil,after=ok and after or nil})
        end
      end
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
        .. (ctx and host.coding_agent and not host.task_mode and test_expectation_note(result,ctx.state) or "")
        .. (ctx and host.coding_agent and fixture_exhaustion_note(result,ctx.state) or "")
        .. (baseline_ok and ("\nbaseline_comparison=no_new_failures failing=" .. baseline_count
          .. " (every failing test also failed with this command before your first edit; a test you meant to fix"
          .. " still fails if listed. Verify the change with a passing focused test)") or "")
        .. "\nstdout:\n" .. result.stdout
        .. "\nstderr:\n" .. result.stderr
    end,
  }
end

local result_read_parameters = { id = { type = "string", maxLength = 80 },
  offset = { type = "integer", minimum = 0 } }
local result_read_description = "Read a saved large tool result in byte-offset pages. Offsets are 0-based; next_offset continues without repeating. saved_eof ends stored content; saved_truncated means original result bytes were omitted. Neither certifies upstream execution or output completeness."
if host.coding_agent then
  result_read_parameters.find = { type = "string", minLength = 1, maxLength = 128 }
  result_read_description = result_read_description
    .. " Use find to jump to the first literal match at or after offset in saved bytes. match_offset locates it. Omit find to read nearby bytes by offset."
end
h.tool {
  name = "result_read", description = result_read_description,
  parameters = h.object(result_read_parameters, { "id" }),
  run = function(a)
    assert(a.id:match("^artifact%-%w[%w_-]*$"), "invalid artifact id")
    local data = assert(host.load(a.id), "result artifact not found")
    local start = (a.offset or 0) + 1
    assert(start <= #data.content + 1, "offset beyond saved output")
    while start <= #data.content and data.content:byte(start) >= 128 and data.content:byte(start) < 192 do start = start + 1 end
    local match_note = ""
    if a.find then
      assert(#a.find > 0, "find must not be empty")
      local match_start = data.content:find(a.find, start, true)
      start = match_start or #data.content + 1
      match_note = match_start and (" match_offset=" .. (match_start - 1)) or " match_found=false"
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

if h.tools and h.tools.read then
  local read = h.tools.read
  read.description = "Read a UTF-8 file, optionally selecting 1-based lines. A clipped result names the next line."
  read.parameters = h.object({path=path,start_line={type="integer",minimum=1},
    end_line={type="integer",minimum=1}},{"path"})
  if h.tools.write then
    local write = h.tools.write
    local run = write.run
    write.description = "Create or replace a UTF-8 file. Inspect existing content before replacing it."
    write.parameters = h.object({path=path,content=str},{"path","content"})
    write.run = function(a,ctx)
      local outcome=run(a,ctx)
      local receipt=outcome.post_edit_lua_syntax
      h.core_edit_receipts=receipt and {receipt} or nil
      local suffix=receipt and receipt.syntax ~= "valid" and receipt.syntax ~= "ok"
        and ("; Lua syntax "..receipt.syntax..": "..tostring(receipt.error or "unverified")) or ""
      return "wrote "..a.path.." ("..#a.content.." bytes)"..suffix
    end
  end
  if h.tools.edit then
    local edit = h.tools.edit
    local run = edit.run
    edit.description = "Replace exact text in a UTF-8 file. Each old text must occur once in the original."
    edit.parameters = h.object({path=path,edits={type="array",minItems=1,maxItems=16,
      items=h.object({old=str,new=str},{"old","new"})}},{"path","edits"})
    edit.run = function(a,ctx)
      local changes={}
      for _,item in ipairs(a.edits) do
        if item.old~=item.new then changes[#changes+1]=item end
      end
      if #changes==0 then return "edited "..a.path..no_replacements end
      local outcome=run({path=a.path,old=changes[1].old,new=changes[1].new,
        additional={table.unpack(changes,2)}},ctx)
      local receipt=outcome.post_edit_lua_syntax
      h.core_edit_receipts=receipt and {receipt} or nil
      local suffix=receipt and receipt.syntax ~= "valid" and receipt.syntax ~= "ok"
        and ("; Lua syntax "..receipt.syntax..": "..tostring(receipt.error or "unverified")) or ""
      return "edited "..a.path.." ("..#changes.." replacements)"..suffix
    end
  end
  if h.tools.exec then
    local exec = h.tools.exec
    local run = exec.run
    -- Embedded edit checks (h.run_edit_check) pass an argv; keep that route.
    exec.run_argv = run
    exec.description = "Run a shell command from the workspace. Output, time and background processes are bounded."
    exec.parameters = h.object({command=str,timeout_secs={type="integer",minimum=1,
      maximum=h.config.command_timeout_secs}},{"command"})
    exec.run = function(a,ctx)
      assert(#a.command>0,"command is empty")
      assert(host.allow_exec,"exec is disabled for this conversation; use /exec on for a new conversation")
      return run({argv={"/bin/sh","-c",a.command},timeout_secs=a.timeout_secs,
        _policy_access=a._policy_access},ctx)
    end
  end
  local result = h.tools.result_read
  result.description = "Read a saved large tool result from a byte offset."
  result.parameters = h.object({id={type="string",maxLength=80},
    offset={type="integer",minimum=0}},{"id"})
end
