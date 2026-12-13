-- Opt-in (Full, --extensions +todo): a task list the model keeps up to date while it works,
-- shown in the conversation as Claude Code shows its to-do list. It changes no files and
-- carries no authority; the list lives only in this turn's tool results.
local h = hrns
h.tool {
  name = "todo",
  description = "Keep a short task list for multi-step work: send the whole list each time, with each "
    .. "item's status. Mark one item in_progress while you work on it and completed as soon as it is done.",
  parameters = h.object({
    items = { type = "array", minItems = 1, maxItems = 20, items = h.object({
      text = { type = "string", maxLength = 200 },
      status = { type = "string", enum = { "pending", "in_progress", "completed" } },
    }, { "text", "status" }) },
  }, { "items" }),
  run = function(a)
    local mark = { pending = "☐", in_progress = "▶", completed = "☒" }
    local lines = {}
    for _, item in ipairs(a.items) do
      lines[#lines + 1] = (mark[item.status] or "☐") .. " " .. item.text
    end
    return table.concat(lines, "\n")
  end,
}
