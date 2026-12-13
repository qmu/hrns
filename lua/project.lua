-- Full-only project context. Keep the smaller tiers' startup and prompt budget unchanged.
local h = hrns
local root_instructions = h.project_instructions

function h.project_instructions()
  local sections = {}
  local root = root_instructions()
  if root then sections[#sections + 1] = "Root AGENTS.md (whole workspace):\n" .. root end
  -- Without AGENTS.md, a root CLAUDE.md (Claude Code's file) is the workspace's instructions.
  if not root then
    local ok, page = pcall(host.read_page, "CLAUDE.md", 0, 3072)
    if ok and page.content ~= "" then
      sections[#sections + 1] = "Root CLAUDE.md (whole workspace; no AGENTS.md):\n" .. page.content
        .. (page.eof and "" or "\n[More instructions exist; read CLAUDE.md before changing files.]")
    end
  end
  if root and root:find("CLAUDE.md", 1, true) then
    local ok, page = pcall(host.read_page, "CLAUDE.md", 0, 3072)
    if ok then
      sections[#sections + 1] = "Referenced root CLAUDE.md (whole workspace):\n"
        .. page.content .. (page.eof and "" or
          "\n[More instructions exist; read CLAUDE.md before changing files.]")
    else
      sections[#sections + 1] = "Referenced CLAUDE.md unreadable; inspect it before changing files."
    end
  end

  local ok, files = pcall(host.files, ".")
  if not ok then
    sections[#sections + 1] = "Nested AGENTS.md discovery unavailable; inspect relevant directories before editing."
  else
    local count, bytes, omitted = 0, 0, false
    for _, path in ipairs(files.paths) do
      if path ~= "AGENTS.md" and path:match("/AGENTS%.md$") then
        if count >= 8 or bytes >= 8192 then omitted = true; break end
        local scope = path:sub(1, -10)
        if #path > 256 then omitted = true; break end
        local header = "Scoped " .. h.encode(path) .. " (only " .. h.encode(scope)
          .. " and its descendants):\n"
        local available = math.min(1024, 8192 - bytes - #header - 110)
        if available < 128 then omitted = true; break end
        local read_ok, page = pcall(host.read_page, path, 0, available)
        local content
        if read_ok then
          content = page.content
          if not page.eof then content = content .. "\n[More instructions exist; read this AGENTS.md before changing files in its subtree.]" end
        else
          content = "[Unreadable; inspect this AGENTS.md before changing files in its subtree.]"
        end
        local section = header .. content
        sections[#sections + 1] = section
        bytes = bytes + #section
        if read_ok and content:find("CLAUDE.md", 1, true) then
          local referenced = scope .. "CLAUDE.md"
          local label = "Referenced scoped " .. h.encode(referenced) .. " (only "
            .. h.encode(scope) .. " and its descendants):\n"
          local room = math.min(1024, 8192 - bytes - #label - 110)
          if room >= 128 then
            local ref_ok, ref_page = pcall(host.read_page, referenced, 0, room)
            local ref_content
            if ref_ok then
              ref_content = ref_page.content
              if not ref_page.eof then
                ref_content = ref_content .. "\n[More instructions exist; read this CLAUDE.md before changing files in its subtree.]"
              end
            else
              ref_content = "[Unreadable; inspect this CLAUDE.md before changing files in its subtree.]"
            end
            local ref_section = label .. ref_content
            sections[#sections + 1] = ref_section
            bytes = bytes + #ref_section
          else
            omitted = true
          end
        end
        count = count + 1
      end
    end
    if omitted or files.truncated then
      sections[#sections + 1] = "Additional project paths or AGENTS.md files may be omitted; inspect the target directory before editing."
    end
  end
  if #sections == 0 then return false end
  return table.concat(sections, "\n")
end

h.on("before_request", function(request, state)
  local previous = state.project_instructions
  h.refresh_project_instructions(state)
  if previous ~= state.project_instructions then request.messages = state.messages end
end)

h.command { name = "init", description = "AGENTS.md を作成・更新",
  prompt = "Inspect this repository and create or update AGENTS.md with concise build, test and convention notes a future coding agent needs. Keep it short." }
h.command { name = "review", description = "未コミットの変更をレビュー",
  prompt = "Review the uncommitted changes in this repository for correctness bugs. Do not edit files. Report findings most severe first, with file and line." }
