local h = hrns
h.prompt{id="workflow",text="Use plan when a task needs several steps; update it as work proceeds."}
-- Advisory snapshot from a parent that owns the hard wall deadline. This policy
-- neither extends that deadline nor changes evidence required for completion.
local function parent_wall_closing(budget)
  return type(budget.wall_time_remaining_ms) == "number"
    and budget.wall_time_remaining_ms <= 30000
end
-- Ordinary final-response schema filtering is advisory. Native history keeps
-- declarations stable and restricts dispatch to that same completion subset.
local function final_response_only(state,budget)
  if (state.depth or 0) ~= 0 then return false end
  if host.task_mode then return budget.requests_remaining == 1 end
-- Reserve one measured request for the final report. Doubling recent input
-- can withdraw editing tools while there is still room for one edit and a
-- smaller completion request, as the Full self-host queue condition showed.
  local recent = type(budget.last_measured_input_tokens) == "number"
    and budget.last_measured_input_tokens or 0
  local reserve = math.max(math.min(16384,math.floor(h.config.context_bytes/8)),
    math.min(recent, math.floor(h.config.max_total_tokens/4), math.floor(h.config.context_bytes/2)))
  return h.policy.final_response_reserve and (budget.requests_remaining == 1
    or (budget.token_threshold_remaining < h.config.max_total_tokens
      and budget.token_threshold_remaining <= reserve))
end
function h.return_tools(request, state, budget)
  state.native_final_bookkeeping_only, state.native_final_tools = nil, nil
  if not final_response_only(state,budget) or type(request.tools) ~= "table" then return end
  local returning, can_finish = h.array({}), false
  local native = h.has_native_history and h.has_native_history(state)
  local has_plan = type(state.plan) == "table" and #state.plan > 0
  local has_goal = type(state.goal_v1) == "table"
  for _, tool in ipairs(request.tools) do
    local name = tool["function"] and tool["function"].name
    if name == "finish" then can_finish = true end
    if name and h.tools[name] and h.tools[name].finish_bookkeeping == true
      and (name ~= "plan" or has_plan or has_goal or (native and not host.task_mode)) then
      table.insert(returning, tool)
    end
  end
  if native then
    -- Keep the signed prefix's declarations; dispatch still permits only the
    -- same completion subset. Never restore tools excluded by the caller.
    state.native_final_bookkeeping_only, state.native_final_tools = true, {}
    for _, tool in ipairs(returning) do state.native_final_tools[tool["function"].name] = true end
    return
  end
  if host.task_mode then
    if can_finish then request.tools = returning end
  else
    request.tools = #returning > 0 and returning or nil
  end
  -- Never introduce a tool excluded by the caller or into a summary request.
end

-- A command's exit status is not behavioral proof.
local failed_commands = {}
h.on("tool_end", function(event, state)
  if event.deferred then return end
  if event.name ~= "exec" then return end
  local code = type(event.result) == "string" and event.result:match("^exit_code=(%-?%d+)")
  failed_commands[state.id] = code and tonumber(code) ~= 0 and tonumber(code) or nil
end)

-- Offer verification advice before the next request.
h.on("before_request", function(request, state)
  local code = failed_commands[state.id]
  if not code then return end
  local can_exec = false
  local definitions = type(request.tools) == "table" and request.tools or {}
  for _, tool in ipairs(definitions) do
    if tool["function"] and tool["function"].name == "exec" then can_exec = true end
  end
  if not can_exec then return end
  -- The command result remains in the conversation. Repeat this guidance only
  -- when a later command fails, rather than spending every remaining request.
  failed_commands[state.id] = nil
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, { role = "system", content = "A command returned a nonzero exit status. "
    .. "Check implementation, assertion and runner. For an assertion you added or changed, derive its expected result "
    .. "from the task; correct a wrong expectation with that reasoning. Preserve task-required tests and coverage. "
    .. "If the runner is unavailable, use documented entry points and available tools for a focused check. "
    .. "Inspect missing, clipped or stale evidence; avoid unrelated scaffolding. "
    .. "Do not bypass failing behavioral tests, weaken coverage just to pass, or claim unobserved results. "
    .. "Continue within permissions and budget, or report an honest partial/blocked outcome with what remains unverified." })
  request.messages = messages
  h.emit(state, { type = "verification_feedback", exit_code = code })
end)

-- Recognize direct static checks only; shell scripts remain unknown.
local static_checks = {}
local function static_command(argv)
  local name = h.argv_name(argv)
  if not name then return false end
  if name == "cargo" then return argv[2] == "check" or argv[2] == "build" end
  if name == "node" then return argv[2] == "--check" or argv[2] == "-c" end
  if name ~= "rustc" then return false end
  local source = false
  for _, arg in ipairs(argv) do
    if type(arg) ~= "string" then return false end
    if arg == "--version" or arg == "-V" or arg == "--help" or arg == "-h"
      or arg:match("^%-%-print") or arg:match("^%-%-explain") then return false end
    if arg:match("%.rs$") then source = true end
  end
  return source
end
h.on("tool_end", function(event, state)
  if event.deferred then return end
  if event.name ~= "exec" then return end
  static_checks[state.id] = nil
  if type(event.result) ~= "string" or not event.result:match("^exit_code=0 timed_out=false") then return end
  local ok, args = pcall(h.decode, event.arguments)
  if ok and type(args) == "table" and static_command(h.exec_argv(args)) then static_checks[state.id] = true end
end)
h.on("before_request", function(request, state)
  if not static_checks[state.id] or host.budget_status().requests_remaining <= 1 then return end
  local offered = false
  for _, tool in ipairs(type(request.tools) == "table" and request.tools or {}) do
    if tool["function"] and tool["function"].name == "exec" then offered = true end
  end
  if not offered then return end
  static_checks[state.id] = nil
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, {role="system", content="The last command compiled or statically checked code successfully. "
    .. "That success alone does not establish behavioral verification. If relevant behavior remains unchecked, "
    .. "use the documented entry point and available toolchain for a focused execution within remaining authority and budget. "
    .. "When temporary build artifacts do not survive calls, compile and run in one invocation. "
    .. "Do not repeat adequate checks or claim unseen results; an honest partial with verification limits remains allowed."})
  request.messages = messages
  h.emit(state, {type="static_check_feedback"})
end)

local item = h.object({
  id = { type = "string", maxLength = 40 },
  description = { type = "string", maxLength = 512 },
  status = { type = "string", enum = h.array({ "pending", "in_progress", "done", "blocked" }) },
  evidence = { type = "string", maxLength = 1024 },
}, { "id", "description", "status" })

local plan_parameters = { items = { type = "array", items = item, maxItems = 32 } }
-- Managed modules use the public task-outcome primitive.
plan_parameters.finish = host.task_mode and h.object({
  status = {type="string", enum=h.array({"completed","partial","blocked","failed","cancelled"})},
  reason_code = {type="string", maxLength=64}, summary = {type="string", maxLength=4096},
  handoff = {type="string", maxLength=4096},
  changed_paths = {type="array", items={type="string", maxLength=4096}, maxItems=64},
}, {"status","reason_code","summary","handoff","changed_paths"})
  or { type = "string", maxLength = 4096 }
if not host.task_mode then
  plan_parameters.finish_status = { type = "string", enum = h.array({"completed","done","partial","blocked","failed"}) }
end
local plan_completion = host.task_mode
  and "After observing checks, include finish as a structured parent outcome to update the plan and return in one call, or use the separate finish tool. Must be last in a bookkeeping-only batch."
  or "Before completion, compare the task requirements with observed checks, including required new regressions and explicit test counts. Passing an existing suite alone does not satisfy a requested additional test. Include finish with the final report to update the plan and finish without another model request. Use finish_status=completed (done is an alias), or omit it, to claim completion with observed evidence. If work remains unfinished and cannot continue, set finish_status=partial, blocked, or failed and state exactly what remains. Must be the last call; do not batch completion with workspace operations."
h.tool {
  name = "plan",
  finish_bookkeeping = true,
  description = "Track substantial work. Omit items to read. Update by id; existing tasks are retained. Done/blocked items require evidence. " .. plan_completion .. " Completion gates still apply.",
  parameters = h.object(plan_parameters),
  run = function(a, ctx)
    local plan = ctx.state.plan or h.array({})
    if a.items then
      local updated = h.decode(h.encode(plan))
      for _, task in ipairs(a.items) do
        assert(#task.id > 0, "task id cannot be empty")
        if task.status == "done" or task.status == "blocked" then
          assert(task.evidence and #task.evidence > 0, "done/blocked tasks need evidence")
        end
        local found = false
        for i, previous in ipairs(updated) do
          if previous.id == task.id then updated[i] = task; found = true; break end
        end
        if not found then table.insert(updated, task) end
      end
      assert(#updated <= 32, "plan exceeds 32 tasks")
      assert(#h.encode(updated) <= math.min(8192, math.floor(h.config.context_bytes / 4)), "plan exceeds context allocation")
      plan = updated
    end
    if a.finish then
      assert(ctx.finish, "completion is unavailable outside the agent loop")
      assert(not a.finish_status or not host.task_mode, "finish_status is for interactive sessions")
      if host.task_mode then
        assert((ctx.depth or 0) == 0, "only the root worker can return a task outcome")
        local note = h.finish_review and h.finish_review(a.finish, ctx.state)
        if note then
          if a.items then ctx.state.plan = plan; h.save(ctx.state) end
          return { plan = plan, finish_accepted = false, note = note }
        end
        host.task_outcome(a.finish)
        ctx.finish(a.finish.summary)
        ctx.state.task_outcome = a.finish
      else
        -- Success claims use the same nil status as an omitted field so every
        -- source-check and unfinished-plan gate still runs.
        local success = a.finish_status == "completed" or a.finish_status == "done"
        ctx.state.finish_status = not success and a.finish_status or nil
        ctx.state.chose_partial = a.finish_status == "partial"
        ctx.finish(a.finish)
        ctx.state.finish_explicit = true
      end
    else
      assert(not a.finish_status, "finish_status requires finish")
    end
    if a.items then
      ctx.state.plan = plan
      h.save(ctx.state)
    end
    return plan
  end,
}

h.on("before_request", function(request, state)
  if state.plan and #state.plan > 0 then
    local serialized = h.encode(state.plan)
    local calls, pending, latest = {}, 0, nil
    for _, message in ipairs(request.messages) do
      if message.role == "assistant" then
        local definitions = type(message.tool_calls) == "table" and message.tool_calls or {}
        for _, call in ipairs(definitions) do
          if call["function"].name == "plan" then
            calls[call.id] = true
            pending = pending + 1
          end
        end
      elseif message.role == "tool" and calls[message.tool_call_id] then
        calls[message.tool_call_id] = nil
        pending = pending - 1
        latest = message.content
      end
    end
    -- Only the latest complete plan result counts. Clipped/error/stale results
    -- and summaries still require the durable plan to be restored explicitly.
    if pending == 0 and latest == serialized then return end
    local messages = h.array({})
    for _, message in ipairs(request.messages) do table.insert(messages, message) end
    local context = "Current work plan:\n" .. serialized
    table.insert(messages, h.external_user(context))
    h.emit(state, { type = "context_injection", content = context })
    request.messages = messages
  end
end)

h.on("before_finish", function(state)
  local outcome = state.task_outcome
  if host.task_mode and (state.depth or 0) == 0 and type(outcome) == "table"
    and (outcome.status == "partial" or outcome.status == "blocked"
      or outcome.status == "failed" or outcome.status == "cancelled") then return end
  local pending = {}
  for _, task in ipairs(state.plan or {}) do
    if task.status == "pending" or task.status == "in_progress" then table.insert(pending, task.id) end
  end
  -- Same-model rounds showed Full stopping with finish_status=partial while a
  -- check it could fix still failed and budget remained; Codex keeps going.
  -- Ask once to continue; a second partial finish is accepted as truthful.
  local chose_partial = state.chose_partial
  state.chose_partial = nil
  if chose_partial and state.finish_status == "partial" and h.policy.partial_nudge and not host.task_mode
    and (state.depth or 0) == 0 and not state.partial_pushed
    and not (h.goal_waiting and h.goal_waiting(state))
    and not parent_wall_closing(host.budget_status and host.budget_status() or {}) then
    state.partial_pushed = true
    return "You chose to finish as partial while budget remains. If what remains is a failing check, a broken"
      .. " existing test or a part of the requested change you have not implemented, continue now and finish"
      .. " when it passes. Checks that the sandbox refuses (sandbox_note) are not yours to work around: do not"
      .. " look for other toolchains, targets or containers to run them. Finish partial again if only such"
      .. " unverifiable checks remain, naming them."
  end
  if #pending > 0 and not host.task_mode and state.finish_status then
    return
  end
  if #pending > 0 then
    return "Work plan still has unfinished tasks: " .. table.concat(pending, ", ")
      .. ". Continue the work, or mark genuinely blocked items with reasons. Record checks before marking tasks done."
  end
end)

-- Advisory only: tool counts and edits do not prove completion.
local work_calls, work_notice, work_pending = {}, {}, {}
local work_edit_pending, work_edited, work_urgent_notice, work_urgent_pending = {}, {}, {}, {}
local work_paths, work_focus_notice, work_focus_pending = {}, {}, {}
local work_pre_edit_notice, work_pre_edit_pending = {}, {}
local progress_started = {}
local progress_fields = { calls=work_calls, notice=work_notice, edited=work_edited,
  urgent=work_urgent_notice, pre_edit=work_pre_edit_notice }
h.on("before_save", function(state)
  if not h.policy.work_progress or (state.depth or 0) ~= 0 or not progress_started[state.id] then return end
  local saved = { version = 1 }
  for key, values in pairs(progress_fields) do saved[key] = values[state.id] end
  state.work_progress_v1 = saved
end)
h.on("run_start", function(event, state)
  local retained = event.resumed and state.work_progress_v1
  progress_started[state.id] = true
  work_calls[state.id], work_notice[state.id], work_pending[state.id] = nil, nil, nil
  work_edit_pending[state.id] = nil
  work_edited[state.id] = nil
  work_urgent_notice[state.id] = nil
  work_urgent_pending[state.id] = nil
  work_pre_edit_notice[state.id], work_pre_edit_pending[state.id] = nil, nil
  work_paths[state.id], work_focus_notice[state.id], work_focus_pending[state.id] = nil, nil, nil
  if type(retained) == "table" and retained.version == 1 then
    for key, values in pairs(progress_fields) do
      local value = retained[key]
      if (key == "calls" or key == "notice") then
        if type(value) == "number" and value >= 0 and value <= 1000000
          and value % 1 == 0 then values[state.id] = value end
      elseif type(value) == "boolean" then values[state.id] = value end
    end
  end
end)
h.on("assistant", function(_, state)
  if work_pending[state.id] then work_notice[state.id] = work_pending[state.id] end
  work_pending[state.id] = nil
  work_edit_pending[state.id] = nil
  if work_urgent_pending[state.id] then work_urgent_notice[state.id] = true end
  work_urgent_pending[state.id] = nil
  if work_pre_edit_pending[state.id] then work_pre_edit_notice[state.id] = true end
  work_pre_edit_pending[state.id] = nil
  if work_focus_pending[state.id] then work_focus_notice[state.id] = work_focus_pending[state.id] end
  work_focus_pending[state.id] = nil
end)
local function source_path(path)
  return type(path) == "string" and #path <= 120 and path:match("^[%w%._/%-]+$")
    and (path:match("%.lua$") or path:match("%.rs$"))
end
h.on("tool_end", function(event, state)
  if event.deferred then return end
  if not h.policy.work_progress or (state.depth or 0) ~= 0 then return end
  if h.direct_change(event) or h.exec_observed_change(event) then
    work_calls[state.id], work_notice[state.id], work_pending[state.id] = nil, nil, nil
    work_edit_pending[state.id] = true
    work_edited[state.id] = true
    work_paths[state.id], work_focus_notice[state.id], work_focus_pending[state.id] = nil, nil, nil
    work_urgent_notice[state.id] = nil
    work_urgent_pending[state.id] = nil
    work_pre_edit_notice[state.id], work_pre_edit_pending[state.id] = nil, nil
    return
  end
  if event.name == "exec" or event.name == "read" or event.name == "read_many" or event.name == "list"
    or event.name == "search" or event.name == "search_many" or event.name == "inspect_project" then
    work_calls[state.id] = (work_calls[state.id] or 0) + 1
  end
  if event.name == "read_many" and type(event.result) == "string" then
    local ok, rows = pcall(h.decode, event.result)
    if ok and type(rows) == "table" then
      local seen = {}
      for _, row in ipairs(rows) do
        if type(row) == "table" and source_path(row.path)
          and type(row.content) == "string" and #row.content > 0 then seen[row.path] = true end
      end
      local visits = work_paths[state.id] or {}
      for path in pairs(seen) do visits[path] = (visits[path] or 0) + 1 end
      work_paths[state.id] = visits
    end
  end
end)

local work_over_notice = {}
function h.work_progress_feedback(request, state)
  local count = work_calls[state.id] or 0
  if (state.depth or 0) ~= 0 then return end
  local edited = work_edit_pending[state.id]
  local budget = host.budget_status()
  local recent = type(budget.last_measured_input_tokens) == "number"
    and budget.last_measured_input_tokens or 0
  local urgent = work_edited[state.id] and not work_urgent_notice[state.id]
    and budget.requests_remaining >= 2
    and type(budget.token_threshold_remaining) == "number"
    and budget.token_threshold_remaining <= math.min(h.config.max_total_tokens / 4,
      math.max(8192, recent * 2 + 8192))
  local pressure = count >= 3 and type(budget.token_threshold_remaining) == "number"
    and budget.token_threshold_remaining <= h.config.max_total_tokens * 2 / 3
    and budget.requests_remaining >= 4
  local pre_edit_check = not work_edited[state.id] and not work_pre_edit_notice[state.id]
    and count >= 3
    and budget.requests_remaining >= 3 and recent > 0
    and type(budget.token_threshold_remaining) == "number"
    and budget.token_threshold_remaining <= recent * 5 + 8192
  local last = work_notice[state.id]
  local focus, most_visits
  for path, visits in pairs(work_paths[state.id] or {}) do
    if visits >= 2 and (not most_visits or visits > most_visits
      or (visits == most_visits and path < focus)) then
      focus, most_visits = path, visits
    end
  end
  local focused = focus and work_focus_notice[state.id] ~= focus and count >= 3
    and budget.requests_remaining >= 3
  local focus_advice = focused and ("Source file " .. h.encode(focus) .. " has been read in multiple requests. "
    .. "Choose the next action now: make a focused edit or patch from the observed range if it is sufficient; "
    .. "if one fact is missing, name that fact and read only its exact range; "
    .. "if the task cannot be finished, report the missing evidence honestly. "
    .. "Do not restart broad repository or handoff discovery for this known source path. "
    .. "Preserve a request for a relevant check after editing. ") or ""
  -- Long self-made verification once held five parallel children for a correct answer written in 26 s.
  local over_checked = work_edited[state.id] and count >= 8 and count >= (work_over_notice[state.id] or 0) + 4
  if not over_checked and not edited and not urgent and not focused and not pre_edit_check and ((not last and not pressure and count < 6)
    or (last and count < last + 6)) then return end
  local verification_hint=""
  if state.source_edit_needs_check and type(state.source_edit_lua_paths)=="table" then
    local paths={}
    for path in pairs(state.source_edit_lua_paths) do
      if type(path)=="string" and #path<=120 then paths[#paths+1]=path end
    end
    table.sort(paths)
    if #paths>0 and #paths<=3 then
      local names={}
      for _,path in ipairs(paths) do names[#names+1]=h.encode(path) end
      verification_hint="Run bundled lua_syntax on each pending Lua path now: "
        .. table.concat(names, ", ") .. ". Then run the relevant behavior check. "
    end
  end
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  local advice = urgent and
    "Verification budget is nearly exhausted after a source edit. This may be the last request with execution tools before the final-report reserve. "
    .. verification_hint
    .. "If another edit is needed and its focused check command is known, set check_argv on write, edit, edit_many or apply_patch so the check runs after successful writes in that same tool call. Otherwise put the edit then exec in this response; a failed edit skips exec. "
    .. "Otherwise, if no relevant build or check has run after the final edit, run one now before further edits or inspection. "
    .. "Keep the observed result and report partial if verification remains unavailable. " or pre_edit_check and
    "Five recent-sized model inputs would exhaust the remaining token budget before a focused edit, behavior check, and final report. "
    .. "If the edit and its focused check are known, use check_argv on the edit so the check runs in the same tool call. "
    .. "Use test paths already shown by inspect_project; if the check location is still unknown, locate it and run it in one exec call after editing. "
    .. focus_advice
    .. "Preserve the check result and report partial if it cannot be observed. " or edited and
    "Workspace change observed. Confirm a relevant build or check after the last edit; if none has run, reserve a model request for it. "
    .. verification_hint
    .. "If the remaining budget is short, run the focused check before further broad inspection. "
    .. "Do not reread handoff or requirements already summarized unless a specific missing rule blocks the check. "
    .. "A failed or missing check is not completion evidence. " or focused and focus_advice or
    "Work progress: " .. count .. " inspection or command calls since the last direct write/edit in this turn. "
    .. (pressure and "Available token threshold is below two thirds of the configured total before a direct edit. Reserve room for implementation and checks. " or "")
    .. "Commands may already have changed files; inspect the diff if so. "
    .. "When the target file and required change are known, call edit, edit_many or apply_patch for the focused correction now, then run the relevant check. "
    .. "If an exact source range is still missing, read only that range and use its result for the edit. "
    .. "After compaction, use the current work summary and retained tool results instead of restarting broad discovery. "
    .. "If the work cannot be completed within the remaining budget, report a truthful partial result with the missing evidence. "
    .. "Continue investigation when it is needed; this notice does not restrict tools or establish completion."
  if over_checked and not urgent then
    work_over_notice[state.id] = count
    advice = count .. " commands have run since your last edit. If the task's stated check passes, finish now with your report: "
      .. "do not write more verification of your own. If it fails, make the edit it calls for."
  end
  table.insert(messages, { role = "system", content = advice })
  request.messages = messages
  if h.emit then
    h.emit(state, { type = "work_progress_feedback", reason = over_checked and "over_checked" or urgent and "verification_urgent"
      or pre_edit_check and "pre_edit_budget" or edited and "edit_observed"
      or focused and "source_revisit" or pressure and "budget_pressure" or "inspection_count",
      inspection_calls = count, requests_remaining = budget.requests_remaining,
      token_threshold_remaining = budget.token_threshold_remaining })
  end
  if urgent then work_urgent_pending[state.id] = true end
  if pre_edit_check then work_pre_edit_pending[state.id] = true end
  if focused then work_focus_pending[state.id] = focus end
  work_pending[state.id] = count
end

-- Retain one observation per built-in inspection tool, without suppressing calls.
local inspections, inspection_notice = {}, {}
local inspection_tools = { list = true, read = true, read_many = true,
  search = true, search_many = true, inspect_project = true }
h.on("tool_end", function(event, state)
  if event.deferred then return end
  if event.is_error or not inspection_tools[event.name] then
    inspections[state.id], inspection_notice[state.id] = nil, nil
    return
  end
  local args = h.decode(event.arguments)
  if (event.name == "list" or event.name == "search") and (args.path == nil or args.path == "") then
    args.path = "."
  end
  local signature = h.encode(args)
  local observations = inspections[state.id] or {}
  inspections[state.id] = observations
  local previous = observations[event.name]
  local observation = { signature = signature, result = event.result, call_id = event.call_id, name = event.name }
  observations[event.name] = observation
  if previous and previous.signature == signature and previous.result == event.result then
    inspection_notice[state.id] = observation
  end
end)

function h.inspection_feedback(request, state)
  local notice = inspection_notice[state.id]
  inspection_notice[state.id] = nil
  if not notice then return end
  local visible = false
  for _, message in ipairs(request.messages) do
    if message.role == "tool" and message.tool_call_id == notice.call_id and message.content == notice.result then
      visible = true; break
    end
  end
  if not visible then return end
  local messages = h.array({})
  for _, message in ipairs(request.messages) do table.insert(messages, message) end
  table.insert(messages, { role = "system", content = "Repeated unchanged inspection: " .. notice.name
    .. ". Its result is already in this context. Use the available evidence to choose the next useful action; "
    .. "batch independent inspections when useful. Repeat an inspection when changes or uncertainty justify it. "
    .. "This notice does not prove the workspace is unchanged or that the task is complete." })
  request.messages = messages
  h.emit(state, { type = "inspection_feedback", tool = notice.name, call_id = notice.call_id })
end

-- Keep specialized parent operations available to an ordinary Full parent turn
-- (TUI or headless) without paying for every large schema on each request during
-- source inspection and editing. Child workers retain their complete tool set.
if h.policy.workflow_parent_tools and not host.task_mode then
  local parent_tools = {
    build_harness=true, deploy_harness=true, reconcile_harness=true,
    resume_harness=true, revise_harness=true, run_pipeline=true,
    run_pipeline_with_repair=true, repair_pipeline_step=true,
    prepare_repaired_pipeline=true, reconcile_pipeline=true,
    resume_pipeline=true,
  }
  if host.parent_deployment_status then parent_tools.deployment_status=true end
  if host.parent_deployment_client then
    if host.parent_deployment_client_initialize then parent_tools.initialize_deployment_client=true end
    parent_tools.deployment_client_status=true
  end
  if host.parent_deployment_authority then
    if host.parent_deployment_authority_initialize then parent_tools.initialize_deployment_authority=true end
    parent_tools.deployment_authority_status=true
  end
  h.tool {
    name="tool_discover",
    description="Find and enable specialized Full parent tools for harness generation, deployment, pipeline execution and repair. Search by name or topic (harness, pipeline, repair), or use parent to show all. Matching tool schemas appear in the next model response; no approval is needed.",
    parameters=h.object({query={type="string",maxLength=64}}, {"query"}),
    run=function(a,ctx)
      local query=a.query:lower()
      assert(#query>=2,"query is too short")
      local names=h.array({})
      for name in pairs(parent_tools) do
        if query=="parent" or name:find(query,1,true) then names[#names+1]=name end
      end
      table.sort(names)
      if #names>0 then
        local enabled=ctx.state.enabled_parent_tools or {}
        for _,name in ipairs(names) do enabled[name]=true end
        ctx.state.enabled_parent_tools=enabled
        h.save(ctx.state)
      end
      local available
      if #names==0 then
        available=h.array({})
        for name in pairs(parent_tools) do available[#available+1]=name end
        table.sort(available)
      end
      return {enabled=names,available=available}
    end,
  }
  h.on("run_start", function(_,state) state.enabled_parent_tools=nil end)
  h.on("before_request", function(request,state)
    if (state.depth or 0)~=0 or type(request.tools)~="table" then return end
    if state.coding_toolset=="full" or (h.config and h.config.stable_tool_interface) then return end  -- recipes/coding_toolset.lua asked for everything
    local offered=h.array({})
    for _,schema in ipairs(request.tools) do
      local name=schema["function"] and schema["function"].name
      if not parent_tools[name] or (state.enabled_parent_tools or {})[name] then
        offered[#offered+1]=schema
      end
    end
    request.tools=offered
  end)
end
