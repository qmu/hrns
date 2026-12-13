-- `hrns plugin`: what to show, what to compare and what to ask. Runs in its own VM with no
-- user plugins. Validation, git, the store and the lockfile are Rust primitives on `store`.
local USAGE = [[usage:
  hrns plugin install URL [--name NAME] [--entry FILE]
  hrns plugin list
  hrns plugin check [NAME]
  hrns plugin update NAME
  hrns plugin rollback NAME [COMMIT]
  hrns plugin remove NAME]]

local function short(commit) return commit:sub(1, 12) end

local function find(rows, name)
  for index, row in ipairs(rows) do
    if row.name == name then return row, index end
  end
end

local function installed(rows, name)
  store.check_name(name)
  local row, index = find(rows, name)
  if not row then store.fail("plugin '" .. name .. "' is not installed") end
  return row, index
end

-- Options must be declared here; anything else, including --yes, is an error.
local function parse(args, first, options, max_positional)
  local values, positional, index = {}, {}, first
  while index <= #args do
    local arg = args[index]
    if options[arg] then
      if values[arg] or args[index + 1] == nil then store.fail(arg .. " needs one value") end
      values[arg] = args[index + 1]
      index = index + 2
    elseif arg:sub(1, 1) == "-" then
      store.fail("unknown argument: " .. arg .. "\n" .. USAGE)
    else
      positional[#positional + 1] = arg
      index = index + 1
    end
  end
  if #positional > max_positional then store.fail(USAGE) end
  return values, positional
end

local function default_name(url)
  local name = url:gsub("/+$", ""):match("([^/:]+)$") or ""
  return (name:gsub("%.git$", ""))
end

-- Best effort over plugin text, to draw attention. The diff is what a person approves.
local function declared_tools(source)
  local tools = {}
  for name in (source or ""):gmatch("hrns%.tool%s*%(?%s*{%s*name%s*=%s*[\"']([%w_%-]+)[\"']") do
    tools[name] = true
  end
  return tools
end

local function show_tool_changes(old, new)
  local before, after, lines = declared_tools(old), declared_tools(new), {}
  for name in pairs(after) do
    if not before[name] then lines[#lines + 1] = "  + " .. name end
  end
  for name in pairs(before) do
    if not after[name] then lines[#lines + 1] = "  - " .. name end
  end
  table.sort(lines)
  if #lines > 0 then store.out("Declared tools changed (best-effort scan):\n" .. table.concat(lines, "\n")) end
end

local commands = {}

function commands.install(args)
  local values, positional = parse(args, 2, {["--name"] = true, ["--entry"] = true}, 1)
  local url = positional[1]
  if not url then store.fail(USAGE) end
  local name = values["--name"] or default_name(url)
  store.check_name(name)
  if values["--entry"] then store.check_entry(values["--entry"]) end
  store.begin()
  local rows = store.read_lock()
  if find(rows, name) then
    store.fail("plugin '" .. name .. "' is already installed; use hrns plugin update, or --name for a different name")
  end
  local work = store.clone(url)
  local commit = store.head(work)
  local entry = values["--entry"] or store.manifest_entry(work, commit)
  local source = store.read_entry(work, commit, entry)
  local row = store.put({name = name, repository = url, commit = commit, entry = entry, sha256 = ""}, source)
  rows[#rows + 1] = row
  store.write_lock(rows)
  store.out("Installed " .. name .. " at " .. short(commit) .. " (" .. entry .. "). It loads at the next launch.")
end

function commands.list(args)
  parse(args, 2, {}, 0)
  local rows = store.read_lock()
  if #rows == 0 then
    store.out("No plugins installed.")
    return
  end
  for _, row in ipairs(rows) do
    local ok, _, why = store.verify(row)
    local status = ok and "verified" or ("NOT LOADED: " .. tostring(why))
    store.out(row.name .. "  " .. short(row.commit) .. "  " .. row.entry .. "  " .. row.repository .. "  " .. status)
  end
end

function commands.check(args)
  local _, positional = parse(args, 2, {}, 1)
  local rows = store.read_lock()
  if positional[1] then rows = {(installed(rows, positional[1]))} end
  if #rows == 0 then store.out("No plugins installed.") end
  local failed = 0
  for _, row in ipairs(rows) do
    local ok, problem = pcall(function()
      local work = store.clone(row.repository)
      local head = store.head(work)
      if head == row.commit then
        store.out(row.name .. ": up to date at " .. short(head))
      elseif store.has_commit(work, row.commit) and store.is_ancestor(work, row.commit, head) then
        store.out(row.name .. ": newer commit " .. short(head) .. " available; `hrns plugin update " .. row.name .. "` reviews it\n"
          .. store.log(work, row.commit, head))
      else
        store.out(row.name .. ": remote head " .. short(head) .. " does not descend from the installed "
          .. short(row.commit) .. " (history was rewritten); `hrns plugin update " .. row.name .. "` reviews it")
      end
    end)
    if not ok then
      failed = failed + 1
      store.out(row.name .. ": check failed: " .. tostring(store.take_error() or problem))
    end
  end
  if failed > 0 then store.fail(failed .. " plugin check(s) failed") end
end

function commands.update(args)
  local _, positional = parse(args, 2, {}, 1)
  if not positional[1] then store.fail(USAGE) end
  store.begin()
  local rows = store.read_lock()
  local row, index = installed(rows, positional[1])
  local work = store.clone(row.repository)
  local head = store.head(work)
  if head == row.commit then
    store.out(row.name .. " is already at " .. short(head) .. ".")
    return
  end
  local source = store.read_entry(work, head, row.entry)
  store.out("Update " .. row.name .. " from " .. row.repository)
  store.out("  " .. short(row.commit) .. " -> " .. short(head) .. "  " .. row.entry)
  local known = store.has_commit(work, row.commit)
  if known and store.is_ancestor(work, row.commit, head) then
    store.out("\nCommits:\n" .. store.log(work, row.commit, head))
  else
    store.out("\nWARNING: the new commit does not descend from the installed one; the remote history was rewritten.")
    store.out("Latest commits:\n" .. store.log_head(work, head))
  end
  local _, retained = store.verify(row)
  show_tool_changes(retained, source)
  if known then
    store.out("\nChanges to " .. row.entry .. ":\n" .. store.diff(work, row.commit, head, row.entry))
  else
    store.out("\nThe installed commit is gone from the remote. Full new " .. row.entry .. ":\n" .. source)
  end
  if not store.confirm("Apply this update to " .. row.name .. "?") then
    store.out("Not changed.")
    return
  end
  rows[index] = store.put({name = row.name, repository = row.repository, commit = head, entry = row.entry, sha256 = ""}, source)
  store.write_lock(rows)
  store.out("Updated " .. row.name .. " to " .. short(head) .. ". It loads at the next launch; running sessions keep what they loaded.")
end

local function select_retained(row, wanted)
  local receipts = store.receipts(row.name)
  if wanted then
    local matches = {}
    for _, receipt in ipairs(receipts) do
      if #wanted >= 7 and receipt.commit:sub(1, #wanted) == wanted then matches[#matches + 1] = receipt end
    end
    if #matches ~= 1 then store.fail("commit " .. wanted .. " does not name exactly one retained version") end
    return matches[1]
  end
  local previous
  for _, receipt in ipairs(receipts) do
    if receipt.commit == row.commit then break end
    previous = receipt
  end
  if not previous then store.fail(row.name .. " has no retained version older than " .. short(row.commit)) end
  return previous
end

function commands.rollback(args)
  local _, positional = parse(args, 2, {}, 2)
  if not positional[1] then store.fail(USAGE) end
  store.begin()
  local rows = store.read_lock()
  local row, index = installed(rows, positional[1])
  local target = select_retained(row, positional[2])
  target.installed_ms = nil
  if target.commit == row.commit then
    store.out(row.name .. " is already at " .. short(row.commit) .. ".")
    return
  end
  local ok, source, why = store.verify(target)
  if not ok then store.fail("retained version " .. short(target.commit) .. " is unusable: " .. tostring(why)) end
  store.out("Roll back " .. row.name .. ": " .. short(row.commit) .. " -> " .. short(target.commit) .. "  " .. target.entry)
  local _, retained = store.verify(row)
  show_tool_changes(retained, source)
  if retained then store.out(store.diff_retained(row, target)) end
  if not store.confirm("Roll back " .. row.name .. "?") then
    store.out("Not changed.")
    return
  end
  rows[index] = target
  store.write_lock(rows)
  store.out("Rolled back " .. row.name .. " to " .. short(target.commit) .. ". It loads at the next launch; running sessions keep what they loaded.")
end

function commands.remove(args)
  local _, positional = parse(args, 2, {}, 1)
  if not positional[1] then store.fail(USAGE) end
  store.begin()
  local rows = store.read_lock()
  local row, index = installed(rows, positional[1])
  store.out("Remove " .. row.name .. " (" .. short(row.commit) .. ", " .. row.repository .. ") from the lockfile.")
  if not store.confirm("Remove " .. row.name .. "?") then
    store.out("Not changed.")
    return
  end
  table.remove(rows, index)
  store.write_lock(rows)
  store.out("Removed " .. row.name .. ". It no longer loads; its retained files stay in the store so running sessions keep working.")
end

function main(args)
  local command = commands[args[1] or ""]
  if not command then store.fail(USAGE) end
  command(args)
end
