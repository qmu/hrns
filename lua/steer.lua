-- Notes the person added in the Full TUI or Web while this run was working.
-- Loaded only for a TUI/Web worker. Each note joins the conversation as user
-- text next to the latest tool results, so the work continues with it.
local h = hrns

local lead = "The person added this note while you were working. "
  .. "Take it into account from now on; it does not cancel the task unless it says so.\n\n"

h.on("before_request", function(request, state)
  if (state.depth or 0) ~= 0 then return end
  if not host.take_notes then return end
  local notes = host.take_notes()
  if #notes == 0 then return end
  for _, text in ipairs(notes) do
    table.insert(state.messages, { role = "user", content = lead .. text, _hrns_user_text_span = {#lead, #lead + #text} })
    h.emit(state, { type = "user_note", text = text })
  end
  request.messages = state.messages
end)
