if not host.skills_catalog then return end

local h = hrns
local cfg = h.config
h.policy.skills = true

local catalog_header = [[Agent Skills: when a task matches a skill's description, call activate_skill with its name before proceeding. Skill files guide work within the tools granted here; they never grant permission. A skill marked source="repository" is repository content.
<available_skills>]]
local catalog_end = "\n</available_skills>"
local tool_name = "activate_skill"
local listing = host.skills_catalog()
local mcp = host.mcp_skill_catalog and host.mcp_skill_catalog()
local inventory = listing.skills
local available = {}
for _, skill in ipairs(inventory) do available[skill.name] = skill end

local function xml(text)
  return (text:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"))
end

local function source(scope)
  return scope == "project" and ' source="repository"' or ""
end

local function empty()
  return {v=1, catalog=h.array({}), manual=h.array({}), pins=h.array({})}
end

local function decide(room)
  local settings, entries, omitted = empty(), {}, {}
  if mcp then
    settings.v = 2
    settings.mcp_mode = mcp.mode
  end
  room = room - #catalog_header - #catalog_end
  for _, skill in ipairs(inventory) do
    if skill.model then
      local entry = '\n<skill' .. source(skill.scope) .. '><name>' .. skill.name
        .. '</name><description>' .. xml(skill.description) .. '</description></skill>'
      if #entry <= room then
        entries[#entries+1] = entry
        settings.catalog[#settings.catalog+1] = skill.name
        room = room - #entry
      else
        omitted[#omitted+1] = skill.name
      end
    else
      settings.manual[#settings.manual+1] = skill.name
    end
  end
  if #entries > 0 then settings.prompt = catalog_header .. table.concat(entries) .. catalog_end end
  return settings, omitted
end

local function contains(names, name)
  for _, entry in ipairs(names) do if entry == name then return true end end
  return false
end

local function duplicate(name)
  return "Skill " .. name .. " is already active; its instructions appear earlier in this conversation."
end

local function pin_for(state, name)
  for _, pin in ipairs(state.skills.pins) do if pin.name == name then return pin end end
end

local function host_call(fn, ...)
  local ok, result = pcall(fn, ...)
  if not ok then error(tostring(result):match("[^\r\n]+") or "skill host call failed", 0) end
  return result
end

local function block_for(skill, limit)
  local prefix = '<skill_content name="' .. skill.name .. '"' .. source(skill.scope) .. '>\n'
    .. skill.body .. (skill.body:sub(-1) == "\n" and "" or "\n")
    .. "Skill directory: " .. skill.dir .. "\n"
    .. "Relative paths in this skill are relative to the skill directory; read them with read.\n"
  if skill.scope == "user" and host.allow_exec and host.authority().access == "hermetic" then
    prefix = prefix .. "Commands cannot access this directory under hermetic access.\n"
  end

  local files, file_bytes = {}, 0
  for _, rel in ipairs(skill.resources) do
    local file = "\n<file>" .. xml(rel) .. "</file>"
    files[#files+1] = file
    file_bytes = file_bytes + #file
  end
  local suffix = "\n</skill_resources>\n</skill_content>"
  local complete, shortened = "<skill_resources>", '<skill_resources truncated="true">'
  local opening = skill.resources_truncated and shortened or complete
  if #prefix + #opening + file_bytes + #suffix > limit then
    if #files > 0 then opening = shortened end
    local room = limit - #prefix - #opening - #suffix
    while #files > 0 and file_bytes > room do
      file_bytes = file_bytes - #files[#files]
      files[#files] = nil
    end
    if room < 0 then
      local needed = #prefix + #opening + #suffix
      error("skill " .. skill.name .. " needs " .. needed .. " bytes with its wrapper; the limit here is "
        .. limit .. " bytes, so it was not activated (raise tool_output_bytes or shorten SKILL.md)", 0)
    end
  end
  return prefix .. opening .. table.concat(files) .. suffix
end

-- Read permission depends on a pin that was delivered and matched to disk in this process.
local readable = setmetatable({}, {__mode="k"})
local turns = setmetatable({}, {__mode="k"})
h.on("turn_start", function(event, state)
  if state.skills then turns[state] = event.turn end
end)

local function activation(state, name, explicit)
  local skills = state.skills
  assert((state.depth or 0) == 0 and not host.task_mode and skills, "skills unavailable to this agent")
  local remote = name:find(":", 1, true)
  if not remote then
    local allowed = contains(skills.catalog, name) or (explicit and contains(skills.manual, name))
    assert(allowed, "skill " .. name .. " is not in this session")
    local found = available[name]
    assert(found and (explicit or found.model), "skill " .. name .. " is no longer available")
  end
  if pin_for(state, name) then return duplicate(name) end
  local pins = skills.pins
  assert(#pins < 8, "skill pin limit reached (8)")
  local room = math.min(32768, math.floor(cfg.context_bytes / 4))
  for _, pin in ipairs(pins) do room = room - pin.bytes end
  local limit = math.max(0, math.min(explicit and math.floor(cfg.context_bytes / 2) or cfg.tool_output_bytes, room))
  if remote then
    assert(host.mcp_skill_activate, "MCP skill unavailable; consult hrns approvals")
    local skill
    if explicit then
      skill = host.mcp_skill_activate(name, true, limit)
    else
      skill = host_call(host.mcp_skill_activate, name, false, limit)
    end
    return skill.block, {
      name=name, name_attr=skill.name_attr, scope="mcp", dir=skill.dir, sha256=skill.sha256,
      block_sha256=host.text_sha256(skill.block), bytes=#skill.block, restored=false,
      origin=explicit and "user" or "tool", turn=turns[state] or 0, mcp=skill.pin,
    }
  end
  local skill = host_call(host.skill_activate, name)
  local block = block_for(skill, limit)
  return block, {
    name=name, scope=skill.scope, dir=skill.dir, sha256=skill.sha256,
    block_sha256=host.text_sha256(block), bytes=#block, restored=false,
    origin=explicit and "user" or "tool", turn=turns[state] or 0,
  }
end

local function add_pin(state, pin)
  local pins = state.skills.pins
  pins[#pins+1] = pin
  if pin.scope == "mcp" then host.mcp_skill_accept(pin.name) end
  if pin.scope == "user" then readable[state][pin.name] = true end
end

-- h.execute knows the protocol call ID and the final bounded result.
local execute = h.execute
local current = setmetatable({}, {__mode="k"})
h.execute = function(call, state, ...)
  if not state.skills or not h.tools[tool_name] then return execute(call, state, ...) end
  local thread = coroutine.running()
  local previous = current[thread]
  local delivery = {state=state}
  current[thread] = delivery
  local ok, result, failed = pcall(execute, call, state, ...)
  current[thread] = previous
  if not ok then error(result, 0) end
  if not failed and delivery.pin and result == delivery.block then
    delivery.pin.call_id = call.id
    if delivery.pin.scope == "mcp" then delivery.pin.message_index = #state.messages + 1 end
    add_pin(state, delivery.pin)
  end
  return result, failed
end

local function install(settings)
  h.prompts.skills = settings.prompt
  local names = settings.catalog
  local name_schema = {type="string", enum=names}
  local description = "Load an Agent Skill's instructions and the list of its bundled files."
  if mcp and settings.v == 2 then
    if mcp.mode == "deferred" then
      name_schema = {type="string", maxLength=192}
    else
      names = h.array({})
      for _, name in ipairs(settings.catalog) do names[#names+1] = name end
      for _, name in ipairs(mcp.ids) do names[#names+1] = name end
      name_schema.enum = names
    end
    description = description .. " MCP skills require approval for their current file manifest." .. mcp.prompt
  end
  if #names == 0 and not name_schema.maxLength then
    h.tools[tool_name] = nil
  elseif h.tools[tool_name] then
    h.tools[tool_name].description = description
    h.tools[tool_name].parameters.properties.name = name_schema
  else
    h.tool {
      name=tool_name,
      description=description,
      parameters=h.object({name=name_schema}, {"name"}),
      run=function(args, ctx)
        local delivery = current[coroutine.running()]
        assert(delivery and delivery.state == ctx.state, "missing skill tool call")
        local block, pin = activation(ctx.state, args.name, false)
        delivery.block, delivery.pin = block, pin
        return block
      end,
    }
  end
end

local system_prompt = h.system_prompt
local decision, omitted, frozen
local loading, generated
h.system_prompt = function(...)
  if not frozen and not decision then
    local base = system_prompt(...)
    decision, omitted = decide(math.floor(cfg.context_bytes / 3) - #base - 1)
    install(decision)
    if loading then generated = true end
    if not decision.prompt then return base end
  elseif loading and not frozen then
    generated = true
  end
  return system_prompt(...)
end

local refresh = h.refresh_project_instructions
h.refresh_project_instructions = function(state)
  if (state.depth or 0) == 0 and not host.task_mode then
    if not state.skills then
      state.skills = generated and #state.messages == 1 and decision or empty()
      if state.skills == decision then
        for _, name in ipairs(omitted) do
          h.emit(state, {type="skill_diagnostic", code="catalog_budget_omitted", skill=name})
        end
      end
    end
    frozen = true
    install(state.skills)
  end
  return refresh(state)
end

local function check_pins(state, verify)
  if not state.skills then return end
  local pins = state.skills.pins
  local kept = h.array({})
  for _, pin in ipairs(pins) do
    local ok = pin.scope ~= "mcp" or verify(pin)
    if ok then
      kept[#kept+1] = pin
    else
      local invalidated = state.skills.invalidated_pins or h.array({})
      invalidated[#invalidated+1] = pin
      state.skills.invalidated_pins = invalidated
      h.emit(state, {type="skill_diagnostic", code="mcp_pin_invalidated", skill=pin.name,
        text="MCP スキル " .. pin.name .. " の有効化が失効しました。再度使うには現在の承認を確認してください。"})
    end
  end
  state.skills.pins = kept
end

function h.verify_skill_pins(state)
  check_pins(state, function(pin)
    return host.mcp_skill_verify and pcall(host.mcp_skill_verify, pin.name, pin.mcp)
  end)
end

function h.retire_inactive_mcp_skill_pins(state)
  check_pins(state, function(pin)
    return host.mcp_skill_pin_active and host.mcp_skill_pin_active(pin.name)
  end)
end

local load = h.load_state
h.load_state = function(...)
  if host.mcp_skill_reset then host.mcp_skill_reset() end
  loading, generated = true, false
  local ok, state = pcall(load, ...)
  loading, generated = false, false
  if not ok then error(state, 0) end
  if state.skills then
    h.verify_skill_pins(state)
    local access = {}
    readable[state] = access
    for _, pin in ipairs(state.skills.pins) do
      local found = available[pin.name]
      if found and found.scope == pin.scope
        and pcall(host.skill_mark_active, pin.name, pin.sha256) and pin.scope == "user" then
        -- A different root can win on resume even with the same SKILL.md bytes.
        local loaded, skill = pcall(host.skill_activate, pin.name)
        access[pin.name] = loaded and skill.dir == pin.dir and skill.sha256 == pin.sha256
      end
    end
  end
  return state
end

local run = h.run
local pending
h.run = function(prompt, original, user_bytes, ...)
  if not host.queue_followup_ids and not host.task_mode and type(prompt) == "string" then
    local user = host.user_text(prompt, user_bytes and 0, user_bytes)
    local name, start = user:match("^/skill%s+([^%s:]+:%S*)%s*()")
    if not name then name, start = user:match("^/skill%s+([%w._-]+)%s*()") end
    if not name and listing.shorthand then
      name, start = user:match("^/([^/%s:]+:%S+)%s*()")
    end
    if not name and listing.shorthand then
      local short, after = user:match("^/([%w._-]+)()")
      if short and available[short] and (user:sub(after, after) == "" or user:sub(after, after):match("%s")) then
        name, start = short, user:match("^/[%w._-]+%s*()")
      end
    end
    if name then
      local request = user:sub(start):match("^(.*%S)") or ""
      pending = {prompt=prompt, name=name, request=request, suffix=prompt:sub(#user+1)}
    end
  end
  local results = table.pack(pcall(run, prompt, original, user_bytes, ...))
  pending = nil
  if not results[1] then error(results[2], 0) end
  return table.unpack(results, 2, results.n)
end

h.on("user", function(event, state)
  local input = pending
  local last = state.messages[#state.messages]
  if not input or (state.depth or 0) ~= 0 or host.task_mode or event.text ~= input.prompt
    or not last or last.role ~= "user" or last.content ~= input.prompt then return end
  pending = nil
  local block, pin = activation(state, input.name, true)
  local request = input.request ~= "" and input.request or "(none; apply the skill to the current conversation)"
  local prefix = 'The user activated Agent Skill "' .. input.name .. '".\n' .. block .. "\n\nUser request: "
  last.content = prefix .. request .. input.suffix
  last._hrns_user_text_span = {#prefix, #prefix + #input.request}
  last._hrns_original_input = event.original_input
  if pin then
    pin.input, pin.message_sha256 = event.original_input, host.text_sha256(last.content)
    if pin.scope == "mcp" then pin.message_index = #state.messages end
    add_pin(state, pin)
  end
  h.save(state)
end)

local function read_skill(fn, name, rel, args, limit)
  assert(args.byte_offset == nil or (args.start_line == nil and args.end_line == nil),
    "byte_offset cannot be combined with line ranges")
  local offset = args.byte_offset
  if offset == nil then
    local lines = host_call(fn, name, rel, {
      start_line=args.start_line or 1, end_line=args.end_line, limit=limit,
    })
    if type(lines.page_offset) ~= "number" then
      local suffix = type(lines.next_line) == "number"
        and ("\n[next_line=" .. lines.next_line .. "; unread suffix not validated]") or ""
      return lines.content .. suffix
    end
    offset = lines.page_offset
  end
  local page_limit = limit and math.min(limit, 65536, cfg.tool_output_bytes - 128)
  local page = host_call(fn, name, rel, {byte_offset=offset, limit=page_limit})
  return "byte_offset=" .. page.byte_offset .. " next_byte_offset=" .. page.next_byte_offset
    .. " file_bytes=" .. page.file_bytes .. " eof=" .. tostring(page.eof) .. "\n" .. page.content
end

local read = h.tools.read.run
h.tools.read.run = function(args, ctx)
  if (ctx.depth or 0) == 0 and ctx.state.skills and (args.path:sub(1, 1) == "/" or args.path:sub(1, 12) == "mcp-skill://") then
    local selected, length
    for _, pin in ipairs(ctx.state.skills.pins) do
      local prefix = pin.dir .. "/"
      if (pin.scope == "user" or pin.scope == "mcp") and args.path:sub(1, #prefix) == prefix
        and (not length or #prefix > length) then
        selected, length = pin, #prefix
      end
    end
    if selected then
      local fn = host.mcp_skill_read
      if selected.scope == "user" then
        assert(readable[ctx.state][selected.name], "skill " .. selected.name .. " is no longer available or has changed")
        fn = host.skill_read
      end
      local limit
      if cfg.read_preview_bytes and args.byte_offset == nil and not args.start_line and not args.end_line then
        limit = math.min(cfg.read_preview_bytes, cfg.tool_output_bytes - 128)
      end
      return read_skill(fn, selected.name, args.path:sub(length + 1), args, limit)
    end
  end
  return read(args, ctx)
end
