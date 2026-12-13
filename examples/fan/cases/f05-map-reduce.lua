-- F5: summarize a document too large for one call. Chunks are summarized at once, then the summaries are grouped and
-- summarized again, level by level, until one is left: the number of levels depends on the document.
-- args: {path = "book.txt", chunk = 12000, group = 8}
return {
  roles = {
    summarize = function(job)
      return { text = model.complete { system = "Summarize faithfully in under 150 words.", prompt = job.text, max_tokens = 300 } }
    end,
  },
  run = function(args)
    local text, size, group = fs.read(args.path, { max_bytes = 64 * 1024 * 1024 }), args.chunk or 12000, args.group or 8
    local parts = {}
    for at = 1, #text, size do parts[#parts + 1] = text:sub(at, at + size - 1) end
    local levels, width = 0, 1
    repeat
      local jobs = {}
      for at = 1, #parts, width do
        jobs[#jobs + 1] = { role = "summarize", text = table.concat(parts, "\n\n", at, math.min(at + width - 1, #parts)) }
      end
      parts = {}
      for _, result in ipairs(fan.map(jobs)) do parts[#parts + 1] = result.ok and result.output.text or "" end
      levels, width = levels + 1, group
    until #parts == 1
    fs.write(args.path .. ".summary.md", parts[1])
    return { levels = levels }
  end,
}
