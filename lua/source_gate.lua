local h = hrns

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
  if host.allow_exec then
    parameters.check_argv={type="array",items={type="string"},minItems=1,maxItems=128}
    parameters.check_timeout_secs={type="integer",minimum=1,
      maximum=h.config.command_timeout_secs}
  end
  return parameters
end

function h.validate_edit_check(a, paths, allowed)
  assert(not a.check_timeout_secs or a.check_argv,
    "check_timeout_secs requires check_argv")
  if not a.check_argv then return end
  assert(host.allow_exec,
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

function h.source_receipt(path, allow_missing)
  return host.file_receipt(path, allow_missing)
end

local function capture_source_receipts(state, paths)
  if type(paths) == "table" and host.file_receipt then
      local receipts = state.source_edit_receipts or {}
      for _, path in ipairs(paths) do
        local count = 0
        for _ in pairs(receipts) do count = count + 1 end
        if type(path) == "string" and #path <= 512 and (receipts[path] or count < 32) then
          local ok, receipt = pcall(h.source_receipt, path, true)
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
  if type(path) ~= "string" or not path:match("%.lua$") then return nil end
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
  if host.task_mode or (state.depth or 0) ~= 0 then return end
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
  if h.source_change_observed(event) then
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
      paths = h.observed_changed_paths(event, h.is_source_path)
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
  if (state.source_edit_receipts_incomplete or state.source_check_binding_failed) then
    state.source_edit_needs_check = true
  end
  if type(state.source_edit_receipts) == "table" then
    for path, saved in pairs(state.source_edit_receipts) do
      local ok, current = pcall(h.source_receipt, path, true)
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
  if not host.tracked_changes or host.task_mode then return end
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
  if (not h.policy or h.policy.verify ~= false) and not host.task_mode and (state.depth or 0) == 0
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

-- Bind checks to the exact pre-command source and executable receipts.
function h.source_check_before(a, state)
  local check_before
  local words = h.exec_argv(a) or a.argv
  if type(state.source_edit_receipts) == "table" then
    local extensions = {}
    for path in pairs(state.source_edit_receipts) do
      local extension = path:match("%.([%w]+)$")
      if extension then extensions[extension] = true end
    end
    local checked_node = node_checked_path(h.encode({argv=words}))
    if source_check_command(h.encode({argv=words}), extensions)
      or (checked_node and state.source_edit_receipts[checked_node]) then
      check_before = {}
      for path in pairs(state.source_edit_receipts) do
        if not checked_node or path == checked_node then
          local ok, receipt = pcall(h.source_receipt, path, true)
          check_before[path] = ok and receipt or {unverified=true}
        end
      end
    end
  end
  local rust_output = rust_test_output(words)
  local rust_sources = rust_output and rust_edited_sources(state)
  local rust_build = state.source_rust_test_build
  local rust_running = type(rust_build) == "table" and rust_workspace_path(words[1]) == rust_build.path
  if rust_running and not rust_build_covers(rust_build,state) then
    state.source_check_binding_failed = true
    rust_build = nil
  end
  return {check_before=check_before, rust_output=rust_output, rust_sources=rust_sources,
    rust_build=rust_build, rust_running=rust_running}
end

function h.source_check_after(a, ctx, result, pending)
  local check_before = pending.check_before
  local rust_output, rust_sources = pending.rust_output, pending.rust_sources
  local rust_build, rust_running = pending.rust_build, pending.rust_running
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
  if result.exit_code ~= 0 and not result.timed_out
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
      local ok, after = pcall(h.source_receipt, path, true)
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
  return rust_check,
    (not host.task_mode and test_expectation_note(result,ctx.state) or "")
    .. fixture_exhaustion_note(result,ctx.state)
    .. (baseline_ok and ("\nbaseline_comparison=no_new_failures failing=" .. baseline_count
      .. " (every failing test also failed with this command before your first edit; a test you meant to fix"
      .. " still fails if listed. Verify the change with a passing focused test)") or "")
end
