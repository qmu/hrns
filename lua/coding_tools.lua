local h = hrns

h.tool {
  name = "source_receipt",
  description = "Return the complete bounded workspace file's byte count and SHA-256 for a guarded write, edit or edit_many. This is a current-file observation, not a lock or snapshot; the guarded operation checks the hash again before writing.",
  parameters = h.object({path={type="string",maxLength=512}}, {"path"}),
  run = function(a) return (h.source_receipt or host.file_receipt)(a.path,false) end,
}
h.tool {
  name = "lua_syntax",
  description = "Compile one bounded workspace Lua file with the bundled Lua parser without executing it. Returns the SHA-256 of the exact checked bytes. A successful syntax check does not establish runtime behavior; run relevant behavior checks before claiming them.",
  parameters = h.object({path={type="string",maxLength=512}}, {"path"}),
  run = function(a) return host.lua_syntax(a.path) end,
}
h.tool {
  name = "lua_syntax_many",
  description = "Compile 1-8 distinct confined Lua files in one call with the bundled parser, without executing them. Returns ordered rows with path, syntax, byte count and SHA-256 of exact checked bytes. A failed file has a bounded error row without hiding later files. Rejects duplicate or non-Lua paths before checking any file. Syntax success does not establish runtime behavior.",
  parameters = h.object({paths={type="array",minItems=1,maxItems=8,
    items={type="string",maxLength=512}}}, {"paths"}),
  run = function(a)
    assert(#a.paths>=1 and #a.paths<=8,"lua_syntax_many requires 1..8 paths")
    local seen={}
    for _, path in ipairs(a.paths) do
      assert(type(path)=="string" and path:match("%.lua$"),
        "lua_syntax_many requires Lua paths")
      assert(not seen[path],"lua_syntax_many paths must be distinct")
      seen[path]=true
    end
    local rows=h.array({})
    for _, path in ipairs(a.paths) do
      local ok, receipt=pcall(host.lua_syntax,path)
      if ok and type(receipt)=="table" then
        rows[#rows+1]=receipt
      else
        rows[#rows+1]={path=path,error=h.truncate(tostring(receipt),256)}
      end
    end
    return rows
  end,
}

if not host.read_only then
  h.tool {
    name = "edit_many",
    description = "Apply 2-8 exact literal replacements to UTF-8 workspace files. Repeated paths are allowed: every match and at_line refers to the original file; same-file ranges must not overlap. Write each path once. Each old must match exactly once unless at_line selects its 1-based starting line; multiple matches on that line still fail. Optional expected_sha256 comes from a content-bearing read_many row or source_receipt. Validate every path, selected match and supplied hash of complete original bytes before any write, then recheck each supplied hash at its write. Validation failure changes nothing. Writes are atomic per file, not as a group; a later I/O error returns applied paths and an uncertain failed path."
      .. (h.post_edit_lua_syntax and " Successful Lua writes receive syntax checks." or "")
      .. (h.run_edit_check and " With Full execution authority, optional check_argv runs a recognized direct build/test only after every write succeeds; partial batches never run it." or ""),
    parameters = h.object(h.edit_check_schema({changes={type="array",minItems=2,maxItems=8,items=h.object({
      path={type="string",maxLength=512},old={type="string",maxLength=16384},new={type="string",maxLength=16384},
      at_line={type="integer",minimum=1},
      expected_sha256={type="string",minLength=64,maxLength=64,pattern="^[0-9a-f]+$"}},
      {"path","old","new"})}}), {"changes"}),
    run = function(a,ctx)
      assert(#a.changes >= 2 and #a.changes <= 8,"edit_many requires 2..8 changes")
      local paths={}
      for _,change in ipairs(a.changes) do paths[#paths+1]=change.path end
      h.validate_edit_check(a,paths,ctx and ctx.allowed)
      local seen,prepared,total = {},{},0
      for _,change in ipairs(a.changes) do
        assert(#change.old>0,"old text cannot be empty")
        assert(change.old~=change.new,"replacement equals old text; no change made")
        local item=seen[change.path]
        if not item then
          local content=host.read(change.path)
          total=total+#content
          assert(total<=524288,"edit_many source bytes exceed 512 KiB")
          item={path=change.path,original=content,ranges={}}
          seen[change.path]=item;prepared[#prepared+1]=item
        end
        local content=item.original
        if change.expected_sha256~=nil then
          local expected=change.expected_sha256
          assert(type(expected)=="string" and #expected==64 and expected:match("^[0-9a-f]+$"),
            "expected_sha256 must be exactly 64 lowercase hex characters")
          assert(host.text_sha256(content)==expected,"expected_sha256 mismatch in "..change.path)
          item.expected_sha256=expected
        end
        local first,last=content:find(change.old,1,true)
        assert(first,"old text not found in "..change.path)
        if change.at_line~=nil then
          assert(type(change.at_line)=="number" and change.at_line>=1 and change.at_line%1==0,
            "at_line must be a positive integer")
          local selected_first,selected_last
          local scanned_to,line=1,1
          repeat
            while true do
              local newline=content:find("\n",scanned_to,true)
              if not newline or newline>=first then break end
              line,scanned_to=line+1,newline+1
            end
            if line==change.at_line then
              assert(not selected_first,"old text is ambiguous on selected line in "..change.path)
              selected_first,selected_last=first,last
            end
            first,last=content:find(change.old,last+1,true)
          until not first
          assert(selected_first,"old text not found at selected line in "..change.path)
          first,last=selected_first,selected_last
        else
          assert(not content:find(change.old,last+1,true),"old text is ambiguous in "..change.path)
        end
        item.ranges[#item.ranges+1]={first=first,last=last,new=change.new}
      end
      for _,item in ipairs(prepared) do
        table.sort(item.ranges,function(left,right)return left.first<right.first end)
        for i=2,#item.ranges do
          assert(item.ranges[i].first>item.ranges[i-1].last,"replacement ranges overlap in "..item.path)
        end
        local updated=item.original
        for i=#item.ranges,1,-1 do
          local range=item.ranges[i]
          updated=updated:sub(1,range.first-1)..range.new..updated:sub(range.last+1)
        end
        assert(updated~=item.original,"combined replacements equal original in "..item.path)
        item.content=updated;item.original=nil;item.ranges=nil
      end
      local changed=h.array({})
      for _,item in ipairs(prepared) do
        local ok,failure=pcall(host.write,item.path,item.content,item.expected_sha256)
        if not ok then
          return {status="partial",changed_paths=changed,uncertain_path=item.path,
            effects_may_have_occurred=true,error=h.truncate(tostring(failure),512)}
        end
        changed[#changed+1]=item.path
      end
      local checks=h.array({})
      for _,item in ipairs(prepared) do
        local receipt=h.post_edit_lua_syntax and h.post_edit_lua_syntax(item.path,item.content)
        if receipt then checks[#checks+1]=receipt end
      end
      local result = {status="completed",changed_paths=changed,files=#changed,post_edit_lua_syntax_many=checks}
      return h.run_edit_check and h.run_edit_check(a,ctx,result,paths) or result
    end,
  }
end

-- These optional arguments extend the internal handlers; core schemas stay frozen.
function h.observe_exec_paths(paths)
  local before = {}
  assert(#paths <= 8, "too many observed paths")
  local seen, path_bytes = {}, 0
  for _, item in ipairs(paths) do
    assert(type(item) == "string" and #item > 0 and #item <= 512 and not seen[item],
      "observed paths must be distinct bounded strings")
    path_bytes = path_bytes + #item
    assert(path_bytes <= 2048, "observed path names exceed limit")
    seen[item] = true
    local ok, receipt = pcall(host.file_receipt, item, true)
    before[item] = ok and receipt or false
  end
  return before
end

function h.observed_exec_paths(paths, before)
  local observations = h.array({})
  for _, item in ipairs(paths) do
    local ok, after = pcall(host.file_receipt, item, true)
    local prior = before[item]
    local status="unverified"
    if prior and ok then
      if prior.missing and after.missing then status="same_absence"
      elseif prior.missing then status="created_bytes"
      elseif after.missing then status="removed_bytes"
      elseif prior.sha256 ~= after.sha256 or prior.bytes ~= after.bytes then status="changed_bytes"
      else status="same_bytes" end
    end
    table.insert(observations, {path=item,status=status,
      before=prior or nil,after=ok and after or nil})
  end
  return observations
end

function h.find_saved_result(find, content, start)
  assert(#find > 0, "find must not be empty")
  local match_start = content:find(find, start, true)
  start = match_start or #content + 1
  local match_note = match_start and (" match_offset=" .. (match_start - 1)) or " match_found=false"
  return start, match_note
end
