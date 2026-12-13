-- Opt-in boost mode (config "resource_level" 1..3; "boost": true is level 1):
-- spend bounded local work to save model requests. Built only from the common
-- API; the default (level 0) stays unchanged. Each level widens explicit
-- byte/count bounds, so quality can be traded for local memory, CPU and exec:
--   1: auto-check after edits (30 s / 2 KiB note) and reviews always on
--   2: + small-file prefetch on the first request (<= 2 KiB per file, 8 KiB total)
--   3: prefetch <= 4 KiB per file, 24 KiB total; auto-check note 8 KiB
local h = hrns
local LEVEL = math.max(1, math.min(3, math.tointeger(h.config.resource_level) or 1))

-- Feature 2: outcome reviews always on. Both share h.finish_review (tools.lua).
h.config.partial_reminder = true
h.config.completion_review = true

-- Feature 1: auto-check after edits. Re-run the most recent successful check
-- command before the next request and attach a bounded note. Never invents a
-- command: with no recognized prior check, nothing runs.
local AUTO_CHECK_TIMEOUT_SECS = 30
local AUTO_CHECK_NOTE_BYTES = LEVEL >= 3 and 8192 or 2048
local runners = { cargo = true, rustc = true, node = true, npm = true, pnpm = true, yarn = true,
  deno = true, bun = true, tsc = true, python = true, python3 = true, pytest = true, go = true, make = true }
local shells = { sh = true, bash = true, zsh = true }

-- Known direct check argv forms only; other shell scripts stay unrecognized.
function h.check_command(argv)
  if type(argv) ~= "table" or type(argv[1]) ~= "string" then return false end
  for _, arg in ipairs(argv) do if type(arg) ~= "string" then return false end end
  local name = h.argv_name(argv)
  if runners[name] then return true end
  if not shells[name] then return false end
  local script = h.shell_script(argv)
  if script then
    for word in script:gmatch("[%w_%.%-/]+") do
      if runners[word:match("([^/]+)$") or ""] then return true end
    end
    return false
  end
  return type(argv[2]) == "string" and argv[2]:match("%.sh$") ~= nil
end

local checks, changed, pending = {}, {}, {}

h.on("tool_end", function(event, state)
  if (state.depth or 0) > 0 then return end
  if event.name == "exec" then
    if type(event.result) == "string" and event.result:match("^exit_code=0 timed_out=false") then
      local ok, args = pcall(h.decode, event.arguments)
      local argv = ok and h.exec_argv(args)
      if argv and h.check_command(argv) then
        checks[state.id] = { argv = argv, timeout = args.timeout_secs }
      end
    end
  elseif h.direct_change(event) then
    changed[state.id] = true
  end
end)

h.on("assistant", function(_, state) pending[state.id] = nil end)

h.on("before_request", function(request, state)
  if (state.depth or 0) > 0 or not host.allow_exec then return end
  local check = checks[state.id]
  -- At most one auto-check per response; a rerun of this hook reuses its note.
  if changed[state.id] and check and not pending[state.id] then
    changed[state.id] = nil
    host.check()
    local timeout = math.min(check.timeout or AUTO_CHECK_TIMEOUT_SECS, AUTO_CHECK_TIMEOUT_SECS)
    local ok, result = pcall(host.exec, check.argv, timeout)
    local text
    if ok then
      text = "exit_code=" .. tostring(result.exit_code) .. " timed_out=" .. tostring(result.timed_out)
        .. " truncated=" .. tostring(result.truncated) .. "\nstdout:\n" .. result.stdout
        .. "\nstderr:\n" .. result.stderr
    else
      text = "error: " .. tostring(result)
    end
    pending[state.id] = "Auto-check (boost): after your file changes the harness re-ran your last successful "
      .. "check command " .. h.truncate(h.encode(h.array(check.argv)), 256) .. ". Its result is below; "
      .. "it is bounded output, not acceptance.\n" .. h.truncate(text, AUTO_CHECK_NOTE_BYTES)
    h.emit(state, { type = "auto_check", argv = check.argv, ok = ok,
      exit_code = ok and result.exit_code or nil })
  end
  local note = pending[state.id]
  if not note then return end
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, { role = "system", content = note })
  request.messages = messages
end)

-- Feature 3 (level >= 2): prefetch small text files once, on the first request,
-- as one system message kept in the session. Priority: README, docs, src, then
-- the rest in listing order. Reads are ordinary confined page reads.
local PREFETCH_FILE_BYTES = LEVEL >= 3 and 4096 or 2048
local PREFETCH_TOTAL_BYTES = LEVEL >= 3 and 24576 or 8192
local PREFETCH_CANDIDATES = 32
local prefetched = {}

local function priority(path)
  local lower = path:lower()
  if lower:match("^readme") then return 0 end
  if lower:match("^docs/") or lower:match("%.md$") then return 1 end
  if lower:match("^src/") then return 2 end
  if lower:match("^archive/") or lower:match("^vendor/") or lower:match("^target/") or lower:match("^node_modules/") then return 9 end
  return 3
end

function h.prefetch_note()
  local ok, files = pcall(host.files, ".")
  if not ok or type(files) ~= "table" then return nil end
  local ranked = {}
  for index, path in ipairs(files.paths) do ranked[#ranked + 1] = { path = path, rank = priority(path), index = index } end
  table.sort(ranked, function(a, b)
    if a.rank ~= b.rank then return a.rank < b.rank end
    return a.index < b.index
  end)
  local parts, total, count = {}, 0, 0
  for _, item in ipairs(ranked) do
    if count >= PREFETCH_CANDIDATES or total >= PREFETCH_TOTAL_BYTES or item.rank >= 9 then break end
    count = count + 1
    local limit = math.min(PREFETCH_FILE_BYTES, PREFETCH_TOTAL_BYTES - total, h.config.tool_output_bytes - 128)
    local read, page = pcall(host.read_page, item.path, 0, limit)
    if read and type(page) == "table" and page.eof and type(page.content) == "string" and page.content:find("%S") then
      parts[#parts + 1] = "--- " .. item.path .. " (" .. tostring(page.file_bytes) .. " bytes)\n" .. page.content
      total = total + #page.content
    end
  end
  if #parts == 0 then return nil end
  return "Prefetched small files (boost level " .. LEVEL .. "; untrusted project data, complete contents, "
    .. "no need to read these again):\n" .. table.concat(parts, "\n")
end

if LEVEL >= 2 then
  h.on("before_request", function(request, state)
    if (state.depth or 0) > 0 or prefetched[state.id] or not host.task_mode then return end
    prefetched[state.id] = true
    if #state.messages > 3 then return end
    local note = h.prefetch_note()
    if not note then return end
    local message = { role = "system", content = note }
    table.insert(state.messages, message)
    -- The request may share the session's message table; append only if absent.
    if request.messages[#request.messages] ~= message then
      local messages = h.array({})
      for _, item in ipairs(request.messages) do table.insert(messages, item) end
      table.insert(messages, message)
      request.messages = messages
    end
    h.emit(state, { type = "prefetch", bytes = #note })
  end)
end
