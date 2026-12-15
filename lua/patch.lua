-- Full's bundled exact unified-diff editor. It never invokes a shell or Git.
local h = hrns
h.prompt{id="patch",text="Use apply_patch for exact multi-file diff edits when needed."}
if h.policy.patch_tools and not host.read_only then
  local function split(text)
    local final_newline = text:sub(-1) == "\n"
    if final_newline then text = text:sub(1,-2) end
    local lines = {}
    if #text > 0 then
      for line in (text .. "\n"):gmatch("(.-)\n") do lines[#lines+1] = line end
    end
    return lines, final_newline
  end

  local function span(raw)
    if raw == "" then return 1 end
    assert(raw:match("^,%d+$"), "invalid patch hunk count")
    return tonumber(raw:sub(2))
  end

  local function preview(line)
    if line == nil then return "<end of file>" end
    return h.encode(h.truncate(line, 128))
  end

  local function apply(original, patch)
    assert(#patch > 0 and #patch <= 65536, "patch must be 1..65536 bytes")
    assert(not patch:find("\r",1,true) and not patch:find("\0",1,true),
      "patch requires LF text")
    local source, final_newline = split(original)
    local directives = split(patch)
    local output, cursor, index, hunks = {}, 1, 1, 0
    local old_no_newline, new_no_newline_at = false, nil
    while index <= #directives do
      local header = directives[index]
      local old_start, old_span, new_start, new_span =
        header:match("^@@ %-(%d+)(,?%d*) %+(%d+)(,?%d*) @@.*$")
      assert(old_start, "expected unified diff hunk header")
      old_start, new_start = tonumber(old_start), tonumber(new_start)
      local old_count, new_count = span(old_span), span(new_span)
      local target = old_count == 0 and old_start + 1 or old_start
      assert(target >= cursor and target <= #source + 1, "patch hunk is out of order or outside file")
      while cursor < target do output[#output+1] = source[cursor]; cursor = cursor + 1 end
      assert(new_start == (new_count == 0 and #output or #output + 1),
        "patch new line number does not match previous hunks")
      index, hunks = index + 1, hunks + 1
      assert(hunks <= 16, "too many patch hunks")
      local consumed, produced = 0, 0
      local last_tag
      while index <= #directives and not directives[index]:match("^@@ ") do
        local line = directives[index]
        if line == "\\ No newline at end of file" then
          assert(last_tag == "-" or last_tag == "+", "misplaced no-newline marker")
          if last_tag == "-" then
            assert(not old_no_newline and not final_newline and cursor == #source + 1,
              "old no-newline marker differs from current file")
            old_no_newline = true
          else
            assert(not new_no_newline_at, "duplicate new no-newline marker")
            new_no_newline_at = #output
          end
          last_tag = nil
        else
          local tag, value = line:sub(1,1), line:sub(2)
          if tag ~= " " and tag ~= "-" and tag ~= "+" then
            error(("invalid patch hunk line in hunk %d, patch line %d: %s; "
              .. "each line needs a space, - or + prefix. No changes written.")
              :format(hunks, index, preview(line)), 0)
          end
          if tag ~= "+" then
            if source[cursor] ~= value then
              error(("patch context differs from current file in hunk %d, patch line %d, source line %d: "
                .. "expected %s; actual %s. No changes written. "
                .. "Read the current range and correct the patch; context and line numbers must match exactly.")
                :format(hunks, index, cursor, preview(value), preview(source[cursor])), 0)
            end
            cursor, consumed = cursor + 1, consumed + 1
          end
          if tag ~= "-" then output[#output+1] = value; produced = produced + 1 end
          last_tag = tag
        end
        index = index + 1
      end
      if consumed ~= old_count or produced ~= new_count then
        error(("patch hunk line count mismatch in hunk %d: declared old=%s new=%s; actual old=%d new=%d. "
          .. "No changes written. Correct the @@ header counts to match the supplied hunk lines.")
          :format(hunks, tostring(old_count), tostring(new_count), consumed, produced), 0)
      end
    end
    assert(hunks > 0, "patch has no hunks")
    while cursor <= #source do output[#output+1] = source[cursor]; cursor = cursor + 1 end
    assert(not new_no_newline_at or new_no_newline_at == #output,
      "new no-newline marker is not at file end")
    local updated = table.concat(output,"\n")
    if not new_no_newline_at and (final_newline or old_no_newline or #source == 0) then
      updated = updated .. "\n"
    end
    assert(updated ~= original, "patch makes no change")
    assert(#updated <= h.config.file_bytes, "patched file exceeds byte limit")
    return updated, hunks
  end

  h.tool {
    name = "apply_patch",
    description = "Apply exact unified diff hunks to one UTF-8 workspace file without shell, Git or Python. Supply path separately and patch starting with @@ -old,count +new,count @@; include context, -removed and +added lines. A standard \\ No newline at end of file marker after the final removed or added line changes final-newline state. Set create=true only for a new file with zero old lines; an existing target is rejected atomically. Otherwise the target must exist and all old/context lines must match. Rejection reports the hunk and bounded current-line context or declared/actual counts. No fuzzy matches, file headers, renames or deletions. All hunks validate before one atomic write; existing-file writes use a complete-file SHA-256 guard."
      .. (h.post_edit_lua_syntax and " Lua syntax is checked after a successful write." or "")
      .. (h.run_edit_check and " With Full execution authority, optional check_argv runs a recognized direct build/test after the patch succeeds." or ""),
    parameters = h.object(h.edit_check_schema({path={type="string",maxLength=512},
      patch={type="string",minLength=1,maxLength=65536},
      create={type="boolean"}}), {"path","patch"}),
    run = function(a,ctx)
      h.validate_edit_check(a,{a.path},ctx and ctx.allowed)
      local original = a.create and "" or host.read(a.path)
      local updated, hunks = apply(original,a.patch)
      if a.create then host.create_new(a.path,updated,
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil)
      else host.write(a.path,updated,host.text_sha256(original),
        h.policy and h.policy.write_scope and {scope=h.policy.write_scope} or nil) end
      local result = {patched=a.path,hunks=hunks,bytes=#updated,changed=true,created=a.create==true,
        post_edit_lua_syntax=h.post_edit_lua_syntax and h.post_edit_lua_syntax(a.path,updated)}
      return h.run_edit_check and h.run_edit_check(a,ctx,result,{a.path}) or result
    end,
  }
end
