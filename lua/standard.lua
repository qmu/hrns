local h = hrns
h.prompt{id="standard",text="Use list and search to locate files, then read relevant ranges."}
if h.check_candidate then
  h.tool {
    name = "check_candidate",
    description = "Submit a Lua candidate to the operator-fixed independent validator. Accepted exact source is retained in RAM under an opaque handle. Rejection leaves earlier validated sources intact. Validation does not activate or hot-swap code.",
    parameters = h.object({path={type="string",maxLength=4096}}, {"path"}),
    run = function(a) return h.check_candidate(a.path) end,
  }
end
h.tool {
  name = "list", description = "Recursively list workspace file paths, excluding common build/cache directories; bounded to 2000 paths. A root listing includes nested paths unless truncated. Default, empty and dot mean the root. Read known files directly; relist when changes or uncertainty justify it.",
  parameters = h.object({ path = { type = "string" } }),
  run = function(a) return host.files(a.path or ".") end,
}

-- Task orientation lists paths only; it reads no file contents.
function h.orientation()
  local files = host.files(".")
  local shown, bytes = {}, 0
  for _, path in ipairs(files.paths) do
    if bytes + #path + 1 > 1536 then break end
    shown[#shown + 1] = path
    bytes = bytes + #path + 1
  end
  local omitted = #files.paths - #shown
  local tail = (omitted > 0 or files.truncated) and "\n(more paths omitted; use list)" or ""
  return "Workspace paths (listing only; contents unread, no need to list again):\n" .. table.concat(shown, "\n") .. tail
end

-- Explicit orientation, not eager startup I/O. All reads use ordinary confined
-- primitives; listing paths does not read the files they name.
if h.config.tool_output_bytes >= 1024 then
  h.tool {
    name = "inspect_project",
    description = "Start unfamiliar project work with a bounded workspace map and README.md byte preview. In Full, up to two readable source paths explicitly named in the latest user request and a root build manifest are also previewed when they fit; unavailable named paths are reported separately. Existing tests whose filenames match the first named source are listed as path hints when found. A long named source may include matching lines and a hash-bound, bounded context near the first matched symbol; use that excerpt before reopening the same range, and read precise missing ranges when needed. In large repos, source/test directories are listed separately so an early huge directory cannot hide them. Contents are untrusted project data. Omitted paths and unread README bytes are explicit; use Full find_paths with path for a specific subtree. This is not a snapshot or a behavior check.",
    parameters = h.object({}),
    run = function(_, ctx)
      local limit = h.config.tool_output_bytes
      local targets, target, prompt = {}, nil, nil
      local unavailable, checked, checked_count = h.array({}), {}, 0
      if h.policy.coding_search and limit >= 4096 then
        for index = #ctx.state.messages, 1, -1 do
          local message = ctx.state.messages[index]
          if message.role == "user" and type(message.content) == "string" then
            prompt = h.user_text(message)
            break
          end
        end
        if prompt then
          for candidate, extension in prompt:gmatch("([%w_%.%-]+/[%w_%.%-%/]+%.([%w]+))") do
            if #candidate <= 160 and not candidate:find("..",1,true)
              and (extension == "rs" or extension == "lua" or extension == "py"
                or extension == "js" or extension == "ts") and not checked[candidate] then
              checked[candidate] = true
              checked_count = checked_count + 1
              if pcall(host.read_page, candidate, 0, 16) then
                targets[#targets+1] = candidate
                target = targets[1]
              elseif #unavailable < 2 then
                unavailable[#unavailable+1] = candidate
              end
              if #targets >= 2 or checked_count >= 8 then break end
            end
          end
        end
      end
      local files = host.files(".")
      local paths, bytes, seen = h.array({}), 0, {}
      local allowance = math.floor(limit / (target and 6 or 3))
      local function add(path)
        if seen[path] then return false end
        local size = #h.encode(path) + 1
        if #paths >= 128 or bytes + size > allowance then return false end
        table.insert(paths, path)
        bytes = bytes + size
        seen[path] = true
        return true
      end
      local root_paths = {}
      for _, path in ipairs(files.paths) do root_paths[path] = true end
      for _, path in ipairs({'AGENTS.md','CLAUDE.md','README.md','Cargo.toml',
          'package.json','pyproject.toml','go.mod'}) do
        if root_paths[path] then add(path) end
      end
      local scoped_truncated = false
      if files.truncated then
        for _, dir in ipairs({'src','tests','test','app','lib'}) do
          local ok, scoped = pcall(host.files, dir)
          if ok then
            scoped_truncated = scoped_truncated or scoped.truncated
            for _, path in ipairs({dir..'/main.rs',dir..'/lib.rs',dir..'/mod.rs',
                dir..'/index.ts',dir..'/index.js'}) do
              for _, found in ipairs(scoped.paths) do
                if found == path then add(found);break end
              end
            end
            local count = 0
            for _, path in ipairs(scoped.paths) do
              if count >= 20 then break end
              if not seen[path] then add(path);count = count + 1 end
            end
          end
        end
      end
      local per_root = {}
      for _, path in ipairs(files.paths) do
        if #paths >= 128 or bytes >= allowance then break end
        local group = string.match(path, '^([^/]+)/') or path
        if (per_root[group] or 0) < 12 and add(path) then
          per_root[group] = (per_root[group] or 0) + 1
        end
      end
      local result = { paths = paths,
        paths_truncated = files.truncated or scoped_truncated or #paths < #files.paths }
      if #unavailable > 0 then result.named_source_unavailable = unavailable end
      if target and h.policy.coding_search then
        local stem = target:match("([^/]+)%.[%w]+$")
        if stem and #stem >= 4 then
          local related = h.array({})
          for _,dir in ipairs({"tests","eval"}) do
            local found_ok, found = pcall(host.find_paths, dir, stem)
            if found_ok and type(found) == "table" and type(found.paths) == "table" then
              for _,path in ipairs(found.paths) do
                local name = path:match("([^/]+)$")
                if name and name:match("^test[_%.]") and #related < 4 then
                  related[#related+1] = path
                end
              end
            end
          end
          if #related > 0 then result.related_tests = related end
        end
      end
      -- JSON escaping can expand every source byte sixfold. Reserve metadata
      -- space before reading, rather than allocating a whole README then clipping.
      local allowance = math.min(target and 384 or 4096,
        math.floor((limit - #h.encode(result) - 512) / 6))
      local ok, page = pcall(host.read_page, "README.md", 0, allowance)
      if ok then
        result.readme = { content = page.content, next_byte_offset = page.next_byte_offset,
          file_bytes = page.file_bytes, eof = page.eof }
      else
        result.readme = { unavailable = true }
      end
      local function preview_source(path, field)
        local receipt_ok, before = pcall(host.file_receipt, path, false)
        -- Keep room for task-word locations after both named previews. A long
        -- prefix without the relevant line costs a model another broad read.
        local preview_cap = targets[2] and math.min(3072, math.floor(limit/5))
          or math.min(4096, math.floor(limit/3))
        local preview_limit = math.min(preview_cap,
          math.max(128, limit-#h.encode(result)-2048))
        while preview_limit >= 128 do
          local read_ok, source = pcall(host.read_lines, path, 1, nil, preview_limit)
          if not read_ok then
            result[field] = {path=path,unavailable=true}
            if #h.encode(result) > limit then result[field] = nil end
            break
          end
          result[field] = {path=path,content=source.content,
            next_line=source.next_line,page_offset=source.page_offset,
            bytes_read=source.bytes_read}
          if #h.encode(result) <= limit then break end
          result[field] = nil
          preview_limit = preview_limit-512
        end
        local preview = result[field]
        if receipt_ok and type(before)=='table' and type(before.sha256)=='string'
          and preview and type(preview.content)=='string' and #preview.content>0
          and type(preview.page_offset)~='number' then
          local after_ok, after = pcall(host.file_receipt, path, false)
          if after_ok and type(after)=='table' and after.sha256==before.sha256 then
            local last = type(preview.next_line)=='number' and preview.next_line-1 or nil
            if not last then
              for line in preview.content:gmatch('[^\n]+') do
                local number = line:match('^(%d+): ')
                if number then last=tonumber(number) end
              end
            end
            if last and last>=1 then
              local seen=ctx.state.read_many_seen or {}
              local prior=seen[path]
              local prefix=prior and prior.sha256==before.sha256 and prior.prefix or 0
              if last>prefix then prefix=last end
              seen[path]={sha256=before.sha256,prefix=prefix,covered={{1,prefix}}}
              ctx.state.read_many_seen=seen
            end
          end
        end
      end
      if targets[1] then preview_source(targets[1],"target_source") end
      if targets[2] then preview_source(targets[2],"additional_source") end
      if h.policy.coding_search and limit >= 4096 then
        local manifest
        for _, path in ipairs({'Cargo.toml','package.json','pyproject.toml','go.mod'}) do
          if root_paths[path] then manifest = path; break end
        end
        if manifest then
          local preview_limit = math.min(1024, math.max(0, (limit-#h.encode(result)-256)//2))
          while preview_limit >= 128 do
            local read_ok, page = pcall(host.read_page, manifest, 0, preview_limit)
            if not read_ok then break end
            result.build_manifest = {path=manifest,content=page.content,
              next_byte_offset=page.next_byte_offset,file_bytes=page.file_bytes,eof=page.eof}
            if #h.encode(result) <= limit then break end
            result.build_manifest = nil
            preview_limit = preview_limit//2
          end
        end
      end
      local function source_matches(target, preview, field)
        if not (target and prompt and preview
          and type(preview.next_line)=='number'
          and limit-#h.encode(result)>=768) then return end
        local location=prompt:find(target,1,true)
        local nearby=location and prompt:sub(location+#target,location+#target+192) or ''
        local searched={}
        local attempts=0
        local function try_word(word)
          local query=word:lower()
          if #query>=7 and #query<=40 and not searched[query]
            and not ({inspect=true,source=true,project=true,without=true,
              relevant=true,focused=true,existing=true,followup=true})[query] then
            searched[query]=true
            attempts=attempts+1
            local ok,found=pcall(host.search_file,target,word,1024,false)
            if ok and type(found)=='table' and type(found.matches)=='table'
              and #found.matches>0 then
              local matches=h.array({})
              for index=1,math.min(4,#found.matches) do
                local row=found.matches[index]
                table.insert(matches,{line=row.line,text=h.truncate(row.text,160)})
              end
              local hint={query=word,matches=matches,truncated=found.truncated}
              local first_line=matches[1] and matches[1].line
              if type(first_line)=='number' and first_line>1 then
                local start_line=math.max(1,first_line-8)
                local room=limit-#h.encode(result)-#h.encode(hint)-96
                local excerpt_limit=math.min(3072,room-256)
                if excerpt_limit>=512 then
                  local before_ok,before=pcall(host.file_receipt,target,false)
                  local read_ok,excerpt=pcall(host.read_lines,target,start_line,
                    first_line+32,excerpt_limit)
                  local after_ok,after=pcall(host.file_receipt,target,false)
                  if before_ok and after_ok and read_ok and type(before)=='table'
                    and type(after)=='table' and type(before.sha256)=='string'
                    and before.sha256==after.sha256 and type(excerpt)=='table'
                    and type(excerpt.content)=='string'
                    and type(excerpt.page_offset)~='number' then
                    hint.context={path=target,start_line=start_line,
                      content=excerpt.content,next_line=excerpt.next_line,
                      sha256=before.sha256}
                  end
                end
              end
              if #h.encode(result)+#h.encode(hint)+48>limit then hint.context=nil end
              if #h.encode(result)+#h.encode(hint)+48<=limit then
                result[field]=hint
                if hint.context then
                  local last=type(hint.context.next_line)=='number'
                    and hint.context.next_line-1 or nil
                  if not last then
                    for line in hint.context.content:gmatch('[^\n]+') do
                      local number=line:match('^(%d+): ')
                      if number then last=tonumber(number) end
                    end
                  end
                  if last and last>=hint.context.start_line then
                    local seen=ctx.state.read_many_seen or {}
                    local prior=seen[target]
                    if prior and prior.sha256~=hint.context.sha256 then prior=nil end
                    local covered=prior and prior.covered or {}
                    covered[#covered+1]={hint.context.start_line,last}
                    if #covered>16 then table.remove(covered,1) end
                    local prefix=prior and prior.prefix or 0
                    if hint.context.start_line<=prefix+1 and last>prefix then prefix=last end
                    seen[target]={sha256=hint.context.sha256,prefix=prefix,covered=covered}
                    ctx.state.read_many_seen=seen
                  end
                end
              end
              return true
            end
          end
          return false
        end
        -- Coding requests often name the symbol immediately before its path:
        -- "change read_many in lua/tools.lua". Prefer that precise symbol over
        -- prose after the path, while leaving the existing after-path hint.
        local before=location and prompt:sub(math.max(1,location-96),location-1) or ''
        local later=location and prompt:sub(location+#target+1,location+#target+768) or ''
        local words,symbols={},{}
        for word in before:gmatch('[%a_][%w_]+') do
          words[#words+1]=word
          if word:find('_',1,true) then symbols[#symbols+1]=word end
        end
        local extension=target:match('%.([%w]+)$')
        -- Rust requests often use Type::method for a short method name.
        -- Search its declaration before a class name or prose word happens
        -- to match a distant line.
        if extension=='rs' then
          for method in (before..' '..later):gmatch('[A-Z][%w_]*::([%a_][%w_]*)') do
            if try_word('fn '..method..'(') or attempts>=6 then return end
          end
        end
        -- Short names such as "edit" are too broad as bare searches, but an
        -- adjacent declaration is precise. Longer underscore symbols still
        -- use the existing literal-symbol hint below.
        for index=#words,1,-1 do
          local word=words[index]
          local lower=word:lower()
          if #word>=3 and #word<=32 and not word:find('_',1,true)
            and not ({full=true,tui=true,source=true,
            file=true,target=true,actual=true,focused=true,regression=true,
            improve=true,change=true,update=true,implement=true})[lower] then
            local declarations=extension=='lua' and {'name = "'..word..'"','function '..word..'('}
              or extension=='rs' and {'fn '..word..'('}
              or extension=='py' and {'def '..word..'('}
              or {'function '..word..'('}
            for _,declaration in ipairs(declarations) do
              if try_word(declaration) or attempts>=6 then return end
            end
            break
          end
        end
        for index=#symbols,1,-1 do
          if try_word(symbols[index]) or attempts>=6 then return end
        end
        -- A task can name the exact function after several clauses describing
        -- behavior. Search that declaration before a generic early prose word
        -- (for example "relative") happens to match a distant decoy.
        for word in later:gmatch('[%a_][%w_]+') do
          if word:find('_',1,true) and #word<=32 then
            local declaration=extension=='rs' and 'fn '..word..'('
              or extension=='py' and 'def '..word..'('
              or extension=='lua' and 'function '..word..'('
              or 'function '..word..'('
            if try_word(declaration) or attempts>=6 then return end
            if try_word(word) or attempts>=6 then return end
          end
        end
        for word in nearby:gmatch('[%a_][%w_]+') do
          if try_word(word) or attempts>=6 then return end
        end
      end
      source_matches(target, result.target_source, 'target_matches')
      if h.policy.coding_search then
        source_matches(targets[2], result.additional_source, 'additional_matches')
      end
      assert(#h.encode(result) <= limit, "project inspection exceeds output allocation")
      return result
    end,
  }
end

if h.policy.coding_search and h.config.tool_output_bytes >= 1024 then
  h.tool {
    name = "find_paths",
    description = "Find workspace paths by a literal filename or path fragment (ASCII case-insensitive), without searching file contents. A bounded breadth-first native scan finds shallow files even when a large nested directory exceeds the ordinary recursive listing; set path to search a specific subtree. Returns at most 64 paths, with separate result and listing truncation flags.",
    parameters = h.object({query={type="string",maxLength=128},path={type="string",maxLength=256}}, {"query"}),
    run = function(a)
      assert(#a.query > 0, "empty path query")
      return host.find_paths(a.path or ".", a.query)
    end,
  }
end

local search_properties = { query = { type = "string", maxLength = 1024 },
  path = { type = "string" } }
if h.policy.coding_search then
  search_properties.case_sensitive = { type = "boolean" }
  search_properties.matches_per_file = { type = "integer", minimum = 1, maximum = 16 }
end
local function search_one(a, budget, max_matches)
    assert(#a.query > 0, "empty search query")
    local files = host.files(a.path or ".")
    local matches, skipped, bytes = h.array({}), 0, 0
    local limited = false
    local function result(truncated)
      local row={matches=matches,truncated=truncated or limited,skipped=skipped}
      if h.policy.coding_search then row.listing_truncated=files.truncated end
      return row
    end
    for _, path in ipairs(files.paths) do
      host.check()
      local ok, found = pcall(host.search_file, path, a.query, math.max(0, budget - 256 - bytes),
         not h.policy.coding_search or a.case_sensitive ~= false)
      if not ok then skipped = skipped + 1
      else
        for index, match in ipairs(found.matches) do
          if a.matches_per_file and index > a.matches_per_file then
            limited = true
            break
          end
          local item = { path = path, line = match.line, text = h.truncate(match.text, 240) }
          bytes = bytes + #h.encode(item) + 1
          if bytes > budget - 256 then
            return result(true)
          end
          table.insert(matches, item)
          if max_matches and #matches>=max_matches then
            return result(true)
          end
        end
        if found.truncated then
          if not a.matches_per_file then return result(true) end
          limited = true
        end
      end
    end
    return result(files.truncated)
end
h.tool {
  name = "search", description = "Search literal text in UTF-8 files. Returns path, line and excerpt. Skips oversized/binary files."
    .. (h.policy.coding_search and " Set path to scope the search. Set matches_per_file=1 to collect the first matching line from each file within the shared output budget. truncated reports omitted matches; listing_truncated reports an incomplete listing. case_sensitive=false ignores ASCII A-Z case only." or ""),
  parameters = h.object(search_properties, { "query" }),
  run = function(a) return search_one(a, h.config.tool_output_bytes) end,
}

if h.policy.coding_search and h.config.tool_output_bytes >= 4096 then
  h.tool {
    name = "search_many",
    description = "Search 1-4 independent literal queries in one bounded call. Each query returns at most 12 matches by default; set max_matches up to 64 if needed. truncated=true means some results may be missing; listing_truncated=true specifically means the file listing stopped early, so narrow by path. Each query has its own matches and skipped count; unused output room can expand a byte-clipped query. case_sensitive defaults to true.",
    parameters = h.object({queries={type="array",minItems=1,maxItems=4,items=h.object({
      query={type="string",maxLength=256},path={type="string",maxLength=256},
      case_sensitive={type="boolean"},max_matches={type="integer",minimum=1,maximum=64}}, {"query"})}}, {"queries"}),
    run = function(a)
      local budget=h.config.tool_output_bytes
      local function search_row(query,row_budget)
        local row={query=query.query,path=query.path}
        local ok,result=pcall(search_one,query,math.max(256,row_budget-256),query.max_matches or 12)
        if ok then
          row.matches=result.matches;row.truncated=result.truncated;row.skipped=result.skipped
          row.listing_truncated=result.listing_truncated
          while #row.matches>0 and #h.encode(row)>row_budget do
            table.remove(row.matches)
            row.truncated=true
          end
        else
          row.error=h.truncate(tostring(result):match("^[^\n]*") or "search failed",128)
        end
        if #h.encode(row)>row_budget then
          local listing_truncated=row.listing_truncated
          row={query=h.truncate(query.query,64),path=query.path and h.truncate(query.path,64) or nil,
            error="search result exceeds output allocation",listing_truncated=listing_truncated}
        end
        return row
      end
      local rows=h.array({})
      local remaining=budget-2
      for index,query in ipairs(a.queries) do
        local left=#a.queries-index+1
        local row_budget=math.floor((remaining-(left-1))/left)
        local row=search_row(query,row_budget)
        table.insert(rows,row)
        remaining=remaining-#h.encode(row)-(left>1 and 1 or 0)
      end
      local clipped=0
      for _,row in ipairs(rows) do
        if row.truncated and row.matches and #row.matches>0 then clipped=clipped+1 end
      end
      for index,row in ipairs(rows) do
        if row.truncated and row.matches and #row.matches>0 then
          local extra=math.floor((budget-#h.encode(rows))/clipped)
          if extra>=256 then
            local expanded=search_row(a.queries[index],#h.encode(row)+extra)
            if expanded.matches and #expanded.matches>#row.matches then
              rows[index]=expanded
              if #h.encode(rows)>budget then rows[index]=row end
            end
          end
          clipped=clipped-1
        end
      end
      assert(#h.encode(rows)<=budget,"search_many exceeds output allocation")
      return rows
    end,
  }
end

-- Skills sit in .skills/<name>/SKILL.md, or where Claude Code keeps them, .claude/skills/<name>/SKILL.md.
local skill_dirs = { ".skills", ".claude/skills" }

function h.skill_context()
  local skills = {}
  for _, dir in ipairs(skill_dirs) do
    local ok, files = pcall(host.files, dir)
    if ok then
      for _, path in ipairs(files.paths) do
        if path:match("/SKILL%.md$") then table.insert(skills, path) end
      end
    end
  end
  if #skills == 0 then return "" end
  return "\nAvailable skills (load with skill_load when relevant):\n"
    .. h.truncate(table.concat(skills, "\n"), 1024)
end

h.tool {
  name = "skill_load", description = "Load a skill's instructions from .skills/<name>/SKILL.md on demand.",
  parameters = h.object({ name = { type = "string", maxLength = 80 } }, { "name" }),
  run = function(a)
    assert(a.name:match("^[%w_-]+$"), "invalid skill name")
    for _, dir in ipairs(skill_dirs) do
      local ok, text = pcall(host.read, dir .. "/" .. a.name .. "/SKILL.md")
      if ok then return text end
    end
    error("no skill named " .. a.name)
  end,
}

if host.allow_exec then
  h.tool {
    name = "git_diff", description = "Inspect unstaged or staged Git changes without external diff helpers.",
    parameters = h.object({ staged = { type = "boolean" } }),
    run = function(a)
      local argv = { "git", "--no-pager", "diff", "--no-ext-diff", "--no-textconv" }
      if a.staged then table.insert(argv, "--cached") end
      return host.exec(argv, 10)
    end,
  }
end
