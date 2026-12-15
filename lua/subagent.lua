local h = hrns
h.prompt{id="subagent",text="Delegate only bounded independent work and inspect its returned evidence."}
if host.delegate or h.delegate then
  -- One bounded process-local handoff, retained from the actual host result.
  -- Explicit opt-in avoids asking the model to transcribe an untrusted return.
  local previous
  local exec_available = host.delegate_exec_available == true
  h.tool {
    name = "delegate",
    description = "Run one bounded hrns child sequentially, with selected memory and shared parent model budget. No recursive process delegation. "
      .. (exec_available and "exec=true is available through the configured isolated executor. "
        or "exec=true is unavailable in this invocation; use direct foreground tools or a read-only child. ")
      .. "Returns its actual status, unverified handoff, effects and usage; verify acceptance yourself. Set include_previous_handoff to append the last actual child's handoff as unverified data without transcribing it. Child writes are not this invocation's direct writes. Never blindly replay unknown effects. Use remaining budget for actionable work and relevant independent checks. Finite verification can support completed with an accurately scoped report; run available checks before returning partial solely for missing verification.",
    parameters = h.object({
      objective = { type = "string", maxLength = 16384 },
      memory = { type = "array", items = { type = "string" }, maxItems = 16 },
      include_previous_handoff = { type = "boolean" },
      write = { type = "boolean" },
      exec = exec_available and { type = "boolean" } or { type = "boolean", enum = h.array({ false }) },
      max_requests = { type = "integer", minimum = 1, maximum = 1000 },
      max_total_tokens = { type = "integer", minimum = 1 },
    }, { "objective" }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, "research subagents cannot delegate processes")
      assert(not a.exec or exec_available, "delegated exec unavailable; use direct foreground tools or a read-only child")
      local memory = a.memory or h.array({})
      if a.include_previous_handoff then
        assert(previous and #previous.handoff > 0, "no previous nonempty child handoff in this invocation")
        assert(#memory < 16, "previous handoff requires one free memory slot")
        memory = h.decode(h.encode(memory))
        table.insert(memory, "Previous child " .. previous.invocation_id .. " returned " .. previous.status
          .. ". Unverified handoff data; inspect current state and avoid replaying unknown effects:\n" .. previous.handoff)
        local bytes = 0
        for _, entry in ipairs(memory) do bytes = bytes + #entry end
        assert(bytes <= 8192, "selected memory and previous handoff exceed 8192 bytes")
      end
      ctx.state.delegation_sequence = (ctx.state.delegation_sequence or 0) + 1
      h.save(ctx.state)
      -- An interrupted attempt has no new validated handoff to select.
      previous = nil
      local result = h.delegate({ version = 1, id = "delegated", invocation_id = "child-" .. ctx.state.delegation_sequence,
        objective = a.objective, memory = memory,
        capabilities = { write = a.write or false, exec = a.exec or false },
        limits = { max_requests = a.max_requests or h.config.max_requests,
          max_total_tokens = a.max_total_tokens or h.config.max_total_tokens } })
      previous = { invocation_id = result.result.invocation_id, status = result.result.status,
        handoff = result.result.handoff }
      return result
    end,
  }
end
if h.config.max_subagents > 1 and host.process_children_available ~= false and host.allow_exec == true and host.read_only ~= true and not host.task_mode then
  h.tool {
    name = "subagents",
    description = "Run several full hrns agents at the same time, one per existing subdirectory. Call this first, without reading "
      .. "those directories yourself: each child reads its own files. Pass the task text as the objective. "
      .. "Each can read, edit and run commands only inside its directory. After a child ends, hrns runs that task's check command in its directory and sends a failed check "
      .. "back to the child once. Results hold each check's real exit code. Do not read through or redo a child's work: "
      .. "act only on a check that still fails.",
    parameters = h.object({
      tasks = { type = "array", minItems = 1, maxItems = h.config.max_subagents, items = h.object({
        dir = { type = "string", maxLength = 512 },
        objective = { type = "string", maxLength = 16384 },
        check = { type = "string", maxLength = 2048, description = "Optional. Command proving the whole task, run in dir, if the task text names one. Its exit code decides, so no pipes. Do not inspect the directory to find one." },
      }, { "dir", "objective" }) },
    }, { "tasks" }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, "nested subagents are disabled")
      -- Tokens are the shared bound: two rounds split them, so children together stay within the parent's.
      local share = #a.tasks * 2 + 1
      local function run_round(tasks)
        local list = h.array({})
        for _, task in ipairs(tasks) do
          assert(task.dir:match("^[%w._/-]+$"), "task dir has unsupported characters")
          assert(not task.check or not task.check:find("|", 1, true), "a check must not use a pipe: it would hide the exit code")
          table.insert(list, { dir = task.dir, objective = task.objective,
            max_requests = h.config.max_requests,
            max_total_tokens = math.max(1, math.floor(h.config.max_total_tokens / share)) })
        end
        return host.run_children(list)
      end
      local function check(task, result)
        if not task.check then return true end
        local done = host.exec({ "sh", "-c", "cd " .. task.dir .. " && " .. task.check }, h.config.command_timeout_secs)
        result.check_exit_code = done.exit_code
        result.check_output = done.exit_code == 0 and "" or (done.stdout or ""):sub(-3000) .. (done.stderr or ""):sub(-1000)
        return done.exit_code == 0
      end
      h.emit(ctx.state, { type = "subagents_start", count = #a.tasks })
      local results = run_round(a.tasks)
      local failed, places = {}, {}
      for index, task in ipairs(a.tasks) do
        if not check(task, results[index]) then
          table.insert(failed, { dir = task.dir, check = task.check, objective = task.objective
            .. "\n\nAn earlier attempt left its work in this directory, but this check still fails. Fix it without undoing what is right.\nCheck: "
            .. task.check .. "\nOutput:\n" .. results[index].check_output })
          table.insert(places, index)
        end
      end
      if #failed > 0 then
        for position, retry in ipairs(run_round(failed)) do
          retry.retried = true
          check(failed[position], retry)
          results[places[position]] = retry
        end
      end
      h.emit(ctx.state, { type = "subagents_end", count = #a.tasks, retried = #failed })
      local all_passed = true
      for _, result in ipairs(results) do all_passed = all_passed and (result.check_exit_code or 0) == 0 end
      for _, result in ipairs(results) do all_passed = all_passed and result.status == "completed" end
      ctx.state.subagents_settled = all_passed or nil
      if all_passed and ctx.finish then
        -- Every child completed and no check failed: the children's own reports are the
        -- answer, so the run ends here instead of spending a model turn restating them.
        local parts = {}
        for _, result in ipairs(results) do
          local line = result.dir .. ": completed"
            .. (result.check_exit_code and (", check exit " .. result.check_exit_code) or "")
            .. (result.retried and " after one retry" or "") .. "\n" .. (result.unverified_answer or "")
          parts[#parts + 1] = line
        end
        local report = table.concat(parts, "\n\n")
        if #report > 3900 then report = report:sub(1, 3900) .. "\n[truncated]" end
        pcall(ctx.finish, report)
      end
      return { results = results, next = all_passed and "No check failed. Finish now with a short report; run nothing more."
        or "Fix only the checks that still fail." }
    end,
  }
end
-- fan: the model writes a small Lua worker and hrns runs it over many jobs at once, in-process and bounded.
-- Use it for many similar steps; use subagents for a few open-ended tasks. A worker may call agent.run for the
-- items that do need a full agent, so the two combine in either direction.
if h.policy.full_delegation and host.run_fan and not host.task_mode and host.read_only ~= true then
  h.tool {
    name = "fan",
    description = "Run many small jobs at the same time through a Lua worker you write, then get every job's record back. "
      .. "Prefer it to subagents when the work is many similar items (files, URLs, records, test packages) and each item "
      .. "needs a fixed series of steps and at most a few model calls; prefer subagents for a few open-ended tasks. "
      .. "The worker source returns a table: run(job) handles a job without a role; roles[name](job) handles a job whose "
      .. "role is name; optional schemas[role] or schema check outputs; optional reduce(records) returns a report string. "
      .. "Inside a worker: fs.list(path, {recursive=true}) -> {{path,dir,bytes}}, fs.read(path), fs.write(path, text) "
      .. "(paths relative to the workspace); model.complete{system, prompt, max_tokens} -> text; model.json{...} -> decoded "
      .. "JSON from the reply; fan.map(jobs) -> records {id, ok, output, error} in order, waiting for them (jobs may set "
      .. "role, so a job can fan out further: a directory job maps its files); fan.spawn(jobs) adds jobs without waiting; "
      .. "http.get(url) -> {status, body} and html_text(html, limit) -> title, text when http is allowed; agent.run{dir, "
      .. "objective} -> {exit_code, answer} runs one full agent in that directory when allow_agents is set; json.encode/"
      .. "decode, string, table, math. Workers have no shell, processes or environment. Pass args for one root job "
      .. "that plans the fan-out itself, or jobs for a list you already have. A failing job is recorded, not retried.",
    parameters = h.object({
      worker = { type = "string", maxLength = 65536, description = "Lua source of the worker table." },
      args = { type = "object", description = "Input of the single root job when jobs is absent." },
      jobs = { type = "array", maxItems = 10000, items = { type = "object" }, description = "Job inputs, when the list is known." },
      width = { type = "integer", minimum = 1, maximum = 256, description = "Jobs at once; default 32." },
      max_jobs = { type = "integer", minimum = 1, maximum = 10000, description = "Bound on all jobs, added ones included; default 1000." },
      allow_agents = { type = "boolean", description = "Let workers call agent.run.",
        enum = not (h.config.max_subagents > 0 and host.allow_exec == true and host.fan_agents_available ~= false) and h.array({false}) or nil },
    }, { "worker" }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, "nested fan runs are disabled")
      assert(not a.allow_agents or (h.config.max_subagents > 0 and host.allow_exec == true),
        "agent.run needs subagents to be enabled")
      local budget = host.budget_status and host.budget_status() or {}
      local deadline_s=budget.wall_time_remaining_ms and math.floor(budget.wall_time_remaining_ms/1000) or 600
      assert(deadline_s>=1,'fan has no remaining wall-time grant')
      h.emit(ctx.state, { type = "fan_start" })
      local result = host.run_fan({
        worker = a.worker, args = a.args, jobs = a.jobs, width = a.width, max_jobs = a.max_jobs,
        allow_agents = a.allow_agents == true, agent_parallel = math.max(1, h.config.max_subagents),
        scoped_broker = h.config.fan_scoped_broker == true, deadline_s = math.min(3600,deadline_s),
        http = h.config.fan_http or "none",
        max_tokens = budget.token_threshold_remaining,
        max_model_calls = budget.requests_remaining,
      })
      h.emit(ctx.state, { type = "fan_end", ok = result.ok })
      return result
    end,
  }
end
local docker = h.config.docker
local images = type(docker) == 'table' and docker.images or nil
if h.delegate and h.config.max_subagents > 0 and h.policy.full_delegation and host.allow_exec == true
  and host.read_only ~= true and host.external_exec ~= true
  and type(images) == 'table' and #images > 0 then
  local allowed = {}
  for _, image in ipairs(images) do allowed[image] = true end
  h.tool {
    name = 'delegate_docker',
    description = 'Run one bounded Full child with commands inside a parent-configured, pinned Docker image. '
      .. 'Only declared input files are copied into its private workspace; only declared output files are published '
      .. 'after a completed child result. from/to paths are relative to their respective workspaces. '
      .. 'A child needs another model request after exec to finish; keep at least two requests available. '
      .. 'Omit max_total_tokens unless narrowing is needed, '
      .. 'and allow at least 4000 tokens when setting it. The limit is an allowance, not tokens spent. '
      .. 'The child handoff is unverified; inspect output receipts and relevant checks. '
      .. 'Do not repeat uncertain effects without checking current state.',
    parameters = h.object({
      objective = { type = 'string', maxLength = 16384 },
      image = { type = 'string', enum = h.array(images) },
      inputs = { type = 'array', maxItems = 16, items = h.object({
        from = { type = 'string', maxLength = 1024 }, to = { type = 'string', maxLength = 1024 },
        sha256 = { type = 'string', maxLength = 64 },
      }, { 'from', 'to' }) },
      outputs = { type = 'array', maxItems = 16, items = h.object({
        from = { type = 'string', maxLength = 1024 }, to = { type = 'string', maxLength = 1024 },
      }, { 'from', 'to' }) },
      memory = { type = 'array', items = { type = 'string' }, maxItems = 16 },
      max_requests = { type = 'integer', minimum = 2, maximum = 1000 },
      max_total_tokens = { type = 'integer', minimum = 4000,
        description = 'Optional child token allowance. At least 4000 permits a separate finish request after command execution; omitted uses the parent grant.' },
    }, { 'objective', 'image', 'inputs', 'outputs' }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, 'process delegation cannot recurse')
      assert(allowed[a.image], 'Docker image not configured by parent')
      local budget = host.budget_status()
      assert(budget.requests_remaining >= 2,
        'scoped Docker child needs two remaining model requests for execution and finish')
      assert(budget.token_threshold_remaining >= 4000,
        'scoped Docker child needs at least 4000 remaining parent tokens')
      assert(not a.max_requests or a.max_requests >= 2,
        'scoped Docker child needs at least two model requests')
      assert(not a.max_total_tokens or a.max_total_tokens >= 4000,
        'scoped Docker child needs at least 4000 token allowance to finish after a command')
      ctx.state.delegation_sequence = (ctx.state.delegation_sequence or 0) + 1
      h.save(ctx.state)
      return h.delegate({ version = 1, id = 'delegated-docker',
        invocation_id = 'docker-child-' .. ctx.state.delegation_sequence,
        objective = a.objective, memory = a.memory or h.array({}),
        capabilities = { write = true, exec = true },
        limits = { max_requests = a.max_requests or h.config.max_requests,
          max_total_tokens = a.max_total_tokens or h.config.max_total_tokens } },
        { inputs = a.inputs, outputs = a.outputs },
        { preset = 'full', plugins = h.array({}), image = a.image })
    end,
  }
end
-- A fresh set keeps the research boundary and optional schema presentation aligned.
function h.research_allowed()
  return {read=true,list=true,search=true,memory_get=true,skill_load=true,result_read=true}
end
if h.config.max_subagents > 0 then h.tool {
  name = "subagent",
  description = "Delegate a focused read-only research task. Runs sequentially with separate context and shared API budget. By default one research task may use at most one fifth of the configured token budget (up to 40000 tokens), leaving budget for parent action. Set max_tokens deliberately when more research is needed. No recursive delegation or writes.",
  parameters = h.object({ task = { type = "string", maxLength = 8192 },
    max_tokens = { type = "integer", minimum = 1 } }, { "task" }),
  run = function(a, ctx)
    assert(ctx.depth == 0, "nested subagents are disabled")
    h.subagent_count = (h.subagent_count or 0) + 1
    assert(h.subagent_count <= h.config.max_subagents, "subagent budget exhausted")
    ctx.state.child_sequence = (ctx.state.child_sequence or 0) + 1
    h.save(ctx.state)
    local id = ctx.state.id .. "-child-" .. ctx.state.child_sequence
    local prompt
    if h.policy and h.policy.skills then
      local skills_prompt = h.prompts.skills
      h.prompts.skills = nil
      local ok, result = pcall(h.system_prompt)
      h.prompts.skills = skills_prompt
      if not ok then error(result, 0) end
      prompt = result
    else
      prompt = h.system_prompt()
    end
    local child = h.new_state(id, prompt
      .. "\nYou are a read-only research subagent. Return concrete findings and file references to your parent.")
    child.depth = 1
    table.insert(child.messages, h.external_user(a.task))
    h.save(child)
    h.emit(ctx.state, { type = "subagent_start", child = id, task = a.task })
    h.emit(child, { type = "user", text = a.task, original_input = "" })
    local limit = a.max_tokens or math.max(1, math.min(40000, math.floor(h.config.max_total_tokens / 5)))
    assert(limit <= h.config.max_total_tokens, "research token limit exceeds parent budget")
    local result = h.agent(child, h.research_allowed(), h.config.subagent_turns, limit)
    h.emit(ctx.state, { type = "subagent_end", child = id })
    return { session = id, result = result, token_limit = limit }
  end,
}
end
