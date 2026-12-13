-- hrns-plugin: adds
-- Recipe: append_writer — large files in chunks.
-- Problem: strong models batch whole files into one reply and hit the reply envelope or
-- the output limit. Fix: an `append` tool so a file can be built across several replies.
-- API: h.tool, host.read, host.write, h.object. Works on every preset with write access.
local h = hrns
if host.read_only then return end
h.tool {
  name = "append",
  description = "Append UTF-8 text to a file, creating it if missing. For files over a few KB: "
    .. "write the first part with write, then add the rest with append, one part per reply.",
  parameters = h.object({ path = { type = "string" }, content = { type = "string" } }, { "path", "content" }),
  run = function(a)
    local ok, existing = pcall(host.read, a.path)
    local text = (ok and existing or "") .. a.content
    host.write(a.path, text)
    return { appended = a.path, bytes = #a.content, total_bytes = #text }
  end,
}
