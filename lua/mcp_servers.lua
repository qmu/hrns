-- Opt-in for root Full sessions. External schemas and results are untrusted data.
local h = hrns
if not host.mcp_plan or host.task_mode then return end

local plan, eager_tools = host.mcp_plan()
h.mcp_disclosure = plan
if plan.prompt ~= "" then h.prompt { id = "mcp_servers", text = plan.prompt } end

local function result(call, name, arguments, ctx)
  local text, app_id, prefix, suffix, trailer = call(name, arguments, ctx.depth)
  ctx.mcp_app_id = app_id
  ctx.mcp_result = { prefix = prefix, suffix = suffix, trailer = trailer }
  return text
end

for _, tool in ipairs(eager_tools) do
  h.tool {
    name = tool.name,
    description = tool.description,
    parameters = tool.parameters,
    run = function(a, ctx) return result(host.mcp_call, tool.name, a, ctx) end,
  }
end

local function permits(name, state)
  return not (h.flow and h.flow.permits) or h.flow.permits(name, state)
end

local deferred_skills = type(host.mcp_search) == "function"
  and type(plan.skills) == "table" and plan.skills.mode == "deferred"
if plan.mode == "deferred" or deferred_skills then
  function h.mcp_preview(name, args)
    if name == "mcp_call" and type(args.target) == "string" then
      return host.mcp_target_label(args.target)
    end
    if name == "mcp_search" and type(args.query) == "string" then
      return host.mcp_search_label(args.query, type(args.server) == "string" and args.server or nil)
    end
  end
  h.tool {
    name = "mcp_search",
    description = deferred_skills and "Search deferred MCP skills and tools by keyword or /regex/."
      or "Search deferred MCP tools by keyword or /regex/ and return schemas for mcp_call.",
    parameters = {
      type = "object", additionalProperties = false, required = h.array({"query"}),
      properties = {
        query = { type = "string", maxLength = 200 },
        server = { type = "string", maxLength = 32 },
        cursor = { type = "string", maxLength = 64 },
        limit = { type = "integer", minimum = 1, maximum = 8 },
      },
    },
    run = function(a, ctx)
      assert(ctx.depth == 0, "MCP search requires the root session")
      assert(permits("mcp_search", ctx.state), "MCP search denied by flow")
      return host.mcp_search(a.query, a.server, a.cursor, a.limit, ctx.call_id, ctx.depth,
        function(name) return permits(name, ctx.state) end)
    end,
  }
end

if plan.mode == "deferred" then
  h.tool {
    name = "mcp_call",
    description = "Call an MCP tool using its target id from mcp_search.",
    parameters = {
      type = "object", additionalProperties = false, required = h.array({"target", "arguments"}),
      properties = {
        target = { type = "string", maxLength = 64 },
        arguments = { type = "object", additionalProperties = true },
      },
    },
    run = function(a, ctx)
      assert(ctx.depth == 0, "MCP tools require the root session")
      assert(#a.target == 64 and a.target:match("^[0-9a-f]+$"), "invalid MCP target")
      local name = "mcp:" .. a.target
      assert(permits("mcp_call", ctx.state) and permits(name, ctx.state), "MCP target denied by flow")
      local allowed, reason = h.before_tool_allowed({
        name = name, arguments = a.arguments, session = ctx.state.id, depth = ctx.depth, invoked_as = "mcp_call",
      }, ctx.state)
      assert(allowed, reason)
      local text = result(host.mcp_call_deferred, a.target, a.arguments, ctx)
      local recent = h.array({a.target})
      for _, target in ipairs(ctx.state.mcp_called_targets or {}) do
        if target ~= a.target and #recent < 32 then recent[#recent + 1] = target end
      end
      ctx.state.mcp_called_targets = recent
      return text
    end,
  }
end

if plan.resource_discovery_failed then
  h.missing_tool = function(name)
    if name == "mcp_resources" or name == "mcp_read_resource" then
      return "MCP connection unavailable"
    end
  end
end

if plan.has_resources then
  h.tool {
    name = "mcp_resources", description = "List the resources the MCP servers offer (optionally one server).",
    parameters = h.object({ server = { type = "string", maxLength = 32 } }),
    run = function(a, ctx)
      assert(ctx.depth == 0, "MCP resources require the root session")
      return host.mcp_resource_list(a.server, nil)
    end,
  }
  h.tool {
    name = "mcp_read_resource", description = "Read one MCP resource by its server and uri.",
    parameters = h.object({ server = { type = "string", maxLength = 32 }, uri = { type = "string", maxLength = 512 } }, { "server", "uri" }),
    run = function(a, ctx)
      assert(ctx.depth == 0, "MCP resources require the root session")
      return host.mcp_resource_read(a.server, a.uri)
    end,
  }
end
