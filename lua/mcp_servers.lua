-- Opt-in (Full, --extensions +mcp_servers, --access full): the tools of the MCP servers (stdio or
-- HTTP) declared in .mcp.json, ~/.hrns/mcp.json or ~/.codex/config.toml, named mcp__SERVER__TOOL,
-- and their resources. Their results come from programs hrns
-- does not confine; treat them as the server's claims.
local h = hrns
if host.mcp_tools and not host.task_mode then
  for _, tool in ipairs(host.mcp_tools()) do
    h.tool {
      name = tool.name,
      description = tool.description ~= "" and tool.description or ("MCP tool " .. tool.name),
      parameters = tool.parameters,
      run = function(a, ctx)
        assert((ctx.depth or 0) == 0, "MCP tools are not nested")
        local text, app_id, prefix, suffix, trailer = host.mcp_call(tool.name, a)
        ctx.mcp_app_id = app_id
        ctx.mcp_result = { prefix = prefix, suffix = suffix, trailer = trailer }
        return text
      end,
    }
  end
end
if host.mcp_resource_list and not host.task_mode then
  h.tool {
    name = "mcp_resources", description = "List the resources the MCP servers offer (optionally one server).",
    parameters = h.object({ server = { type = "string", maxLength = 32 } }),
    run = function(a) return host.mcp_resource_list(a.server, nil) end,
  }
  h.tool {
    name = "mcp_read_resource", description = "Read one MCP resource by its server and uri.",
    parameters = h.object({ server = { type = "string", maxLength = 32 }, uri = { type = "string", maxLength = 512 } }, { "server", "uri" }),
    run = function(a) return host.mcp_resource_read(a.server, a.uri) end,
  }
end
