-- Project MCP history for inference without altering the saved conversation.
local h = hrns

local function skill_block(pin, content, start)
  local opening = '<skill_content name="' .. (pin.name_attr or pin.name) .. '"'
  local first = content:find(opening, start, true)
  while first do
    local block = content:sub(first, first + pin.bytes - 1)
    if #block == pin.bytes and block:sub(-16) == "</skill_content>"
      and host.text_sha256(block) == pin.block_sha256 then return block, first end
    first = content:find(opening, first + #opening, true)
  end
end

function h.skill_activation_at(pin, message)
  local text = message and message.content
  if type(text) ~= "string" then return end
  if pin.restored or pin.origin == "user" then
    if message.role ~= "user" then return end
    local ok, digest = pcall(host.text_sha256, text)
    if not ok or digest ~= pin.message_sha256 then return end
  elseif message.role ~= "tool" or message.tool_call_id ~= pin.call_id or #text ~= pin.bytes then
    return
  end
  return skill_block(pin, text, 1)
end

function h.omit_mcp_skill_content(messages, pins, active)
  if not pins or #pins == 0 then return messages end
  local activations, newer = {}, {}
  for _, live in ipairs(active or {}) do
    if live.scope == "mcp" then newer[live.mcp.approval] = live.message_index end
  end
  for _, pin in ipairs(pins) do
    local index = pin.message_index
    if not index then
      -- Older snapshots only identify an activation by its receipt digest or tool call.
      for i, message in ipairs(messages) do
        if h.skill_activation_at(pin, message) then index = i; break end
      end
    end
    if index and h.skill_activation_at(pin, messages[index]) then
      activations[index] = activations[index] or {}
      table.insert(activations[index], pin)
    end
  end
  local projected = h.array({})
  for i, message in ipairs(messages) do
    local text = message.content
    local clean = text
    for _, pin in ipairs(activations[i] or {}) do
      local block, start = skill_block(pin, clean, 1)
      if block then
        if message.role == "user" and h.is_user_request(message) then
          clean = h.user_text(message)
          break
        end
        clean = clean:sub(1, start - 1) .. "[MCP skill instructions omitted]" .. clean:sub(start + #block)
      end
    end
    if message.role == "tool" and type(text) == "string" then
      local opening = text:match("(<mcp%-skill%-resource [^>]+>)")
      if opening then
        local generation = opening:match(' approval_generation="(%d+)"')
        for _, pin in ipairs(pins) do
          local next_index = newer[pin.mcp.approval]
          if opening:find(' approval_sha256="' .. pin.mcp.approval .. '"', 1, true)
            and (generation == tostring(pin.mcp.generation) or not generation and (not next_index or i < next_index)) then
            clean = "[MCP skill resource omitted]"
            break
          end
        end
      end
    end
    if clean ~= text then
      local filtered = {}
      for key, value in pairs(message) do filtered[key] = value end
      filtered.content = clean
      if message.role == "user" then
        filtered._hrns_user_text_span = {0, h.is_user_request(message) and #clean or 0}
      end
      projected[i] = filtered
    else
      projected[i] = message
    end
  end
  return projected
end

function h.invalidate_unavailable_mcp_pins(state)
  if not state.skills or host.mcp_skill_verify and h.verify_skill_pins then return end
  local kept = h.array({})
  local invalidated = state.skills.invalidated_pins or h.array({})
  for _, pin in ipairs(state.skills.pins) do
    if pin.scope == "mcp" then
      table.insert(invalidated, pin)
    else
      table.insert(kept, pin)
    end
  end
  if #invalidated > 0 then
    state.skills.pins, state.skills.invalidated_pins = kept, invalidated
  end
end

function h.project_mcp_skill_history(messages, state)
  if not state.skills then return messages end
  if h.retire_inactive_mcp_skill_pins then h.retire_inactive_mcp_skill_pins(state) end
  h.invalidate_unavailable_mcp_pins(state)
  return h.omit_mcp_skill_content(messages, state.skills.invalidated_pins, state.skills.pins)
end
