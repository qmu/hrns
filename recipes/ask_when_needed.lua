-- hrns-plugin: adds
-- Optional interaction policy. Local commands start in the workspace boundary;
-- only a visible, recorded TUI answer can widen one command or a simple family.
local h=hrns
assert(h.tools.exec and host.allow_exec and not host.task_mode,
  "ask_when_needed needs a local executable Full session")
h.policy.exec_access="workspace"
h.policy.write_scope="workspace"

local exec=h.tools.exec
local command_schema=exec.parameters.properties.command~=nil
exec.parameters.properties.escalate={type="boolean",description="Retry the same command outside workspace isolation only when required."}
exec.parameters.properties.reason={type="string",maxLength=512,
  description="One-line explanation when escalate=true."}
exec.description="Run "..(command_schema and "a command string" or "argv").." from the workspace. Normal commands use workspace isolation: broad reads, "
  .."writes in the workspace and temporary directory, no external network. "
  .."For network or an outside write, retry the same command with escalate=true and a one-line reason. "
  .."The TUI asks once before widening that command. Push and known destructive commands ask without a retry. "
  .."Output and time are bounded."

local function word(argv,index)
  local value=argv[index] or ""
  return value:match("([^/]+)$") or value
end

local function effective_argv(a)
  if type(a.argv)=="table" then return a.argv end
  if type(a.command)~="string" or a.command=="" then return nil end
  -- A command string is executed through /bin/sh -c. Only plain unquoted
  -- words can be used as a session family; complex shell text stays one call.
  if a.command:match("^[%w%./:_%- ]+$") then
    local words={}
    for value in a.command:gmatch("%S+") do words[#words+1]=value end
    if #words>0 then return words end
  end
  return {"/bin/sh","-c",a.command}
end

local function contains(argv,value)
  for _,item in ipairs(argv) do if item==value then return true end end
  return false
end

local function outside(path)
  local root=host.workspace_root
  return type(path)=="string" and path:sub(1,1)=="/"
    and path~=root and path:sub(1,#root+1)~=root.."/"
end

local function simple(argv)
  if #argv<2 then return false end
  local first=word(argv,1)
  if ({sh=true,bash=true,zsh=true,fish=true,env=true,sudo=true,xargs=true,
    python=true,python3=true,perl=true,ruby=true,node=true})[first] then return false end
  for _,part in ipairs(argv) do
    if type(part)~="string" or part:find("[;&|<>%$`%(\n]") then return false end
  end
  return true
end

local function changing_target(argv)
  for _,part in ipairs(argv) do
    if part=="--repo" or part:match("^%-%-repo=") or part=="--receive-pack"
      or part:match("^%-%-receive%-pack=") or part=="-c" or part:match("^%-c.+")
      or part:match("^[%w+.-]+://") or part:match("^[%w.-]+@[%w.-]+:") then return true end
  end
  return false
end

local function push_url(argv)
  if ({sh=true,bash=true,zsh=true})[word(argv,1)] and argv[2]=="-c" then
    local script=argv[3] or ""
    if script:find("git%s+push") then
      local remote=script:match("git%s+push%s+([%w._/-]+)") or "origin"
      return push_url({"git","push",remote})
    end
  end
  if word(argv,1)~="git" or argv[2]~="push" then return nil end
  local remote="origin"
  for i=3,#argv do
    local part=argv[i]
    if part:sub(1,1)~="-" then remote=part;break end
  end
  if remote:sub(1,1)=="/" or remote:find("://",1,true)
    or remote:match("^[%w.-]+@[%w.-]+:") then return remote end
  local ok,result=pcall(host.exec,{"git","remote","get-url","--push",remote},
    {access="workspace",timeout_secs=5})
  if not ok or result.exit_code~=0 then return false end
  local url=(result.stdout or ""):match("^([^\r\n]+)")
  return url and #url<=2048 and url or false
end

local function dangerous(argv)
  local first,second=word(argv,1),argv[2]
  if ({sh=true,bash=true,zsh=true})[first] and second=="-c" then
    local script=argv[3] or ""
    if script:find("git%s+reset") and script:find("%-%-hard")
      or script:find("git%s+clean") or script:find("git%s+branch%s+%-D")
      or script:find("git%s+push") and (script:find("%-%-force") or script:find("%-f%s")) then return true end
    local removal=script:match("rm%s+%-[%w]*[rR][^;|&]*")
    if removal then for path in removal:gmatch("/[%w%._~/%-]+") do
      if outside(path) then return true end
    end end
  end
  if first=="git" then
    if second=="reset" and contains(argv,"--hard") then return true end
    if second=="clean" then return true end
    if second=="branch" and (contains(argv,"-D") or contains(argv,"--delete")) then return true end
    if second=="push" then
      for _,part in ipairs(argv) do if part=="-f" or part=="--force" or part:match("^%-%-force%-with%-lease") then return true end end
    end
  end
  if first=="rm" then
    local recursive=false
    for _,part in ipairs(argv) do if part:match("^%-[%w]*[rR]") or part=="--recursive" then recursive=true end end
    if recursive then for _,part in ipairs(argv) do if outside(part) then return true end end end
  end
  return false
end

local function outside_write(argv)
  local first=word(argv,1)
  if first=="git" and (argv[2]=="config" or argv[2]=="remote" and
    ({add=true,remove=true,["set-url"]=true,["set-branches"]=true})[argv[3] or ""]) then return true end
  if ({cp=true,mv=true,install=true,tee=true,touch=true,rm=true,sed=true})[first] then
    for _,part in ipairs(argv) do if outside(part) then return true end end
  end
  if ({cp=true,mv=true,install=true,tee=true,touch=true,rm=true,sed=true})[first] then
    for _,part in ipairs(argv) do
      if part:find(".git/config",1,true) or part:find(".git/hooks/",1,true) then return true end
    end
  end
  if ({sh=true,bash=true,zsh=true})[first] and argv[2]=="-c" then
    local script=argv[3] or ""
    if script:find("git%s+config") or script:find("git%s+remote%s+add")
      or script:find("git%s+remote%s+remove") or script:find("git%s+remote%s+set%-url") then return true end
    for path in script:gmatch(">+%s*(/[^%s;&|]+)") do if outside(path) then return true end end
    if script:find(".git/config",1,true) or script:find(".git/hooks",1,true) then
      if script:find(">",1,true) or script:find("sed %-i") or script:find("tee ") then return true end
    end
  end
  return false
end

h.on("before_tool",function(call,state)
  if call.name~="exec" then return true end
  local a=call.arguments
  local argv=effective_argv(a)
  if type(argv)~="table" or #argv==0 then return "Command arguments unavailable" end
  local url=push_url(argv)
  if url==false then return "Push destination URL could not be verified; inspect the remote before retrying" end
  local push_needs_ask=url~=nil and url:sub(1,#host.workspace_root+1)~=host.workspace_root.."/"
  local ask=a.escalate==true or push_needs_ask or dangerous(argv) or outside_write(argv)
  if not ask then return true end
  if a.escalate and (type(a.reason)~="string" or #a.reason==0 or #a.reason>512
    or a.reason:find("[\r\n]")) then
    return "Retry with escalate=true and a one-line reason of at most 512 bytes"
  end
  local key=argv[1].." "..(argv[2] or "")
  local family=simple(argv) and not changing_target(argv)
  state.policy_grants=state.policy_grants or {}
  if family and state.policy_grants[key]==(url or "") then
    a._policy_access="full"
    return true
  end
  local command=h.encode(argv)
  if url then command="送信先 URL: "..url.."\n"..command end
  local choice=host.ask{command=command,reason=a.reason or "(モデルからの説明なし)",
    allow_session=family}
  if choice=="unavailable" then
    state.policy_approval_required=true
    h.policy_approval_required=true
    return "Approval required in the TUI; this headless invocation cannot ask. Command was not run."
  end
  if choice~="once" and choice~="session" then return "Approval denied; command was not run." end
  if choice=="session" and family then state.policy_grants[key]=url or "";h.save(state) end
  a._policy_access="full"
  return true
end)
