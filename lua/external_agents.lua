-- Opt-in (Full, --extensions +external_agents, --access full): consult Claude Code,
-- Codex and Antigravity as read-only parallel children. Their answers are unverified handoffs.
local h = hrns
if host.external_agents and not host.task_mode then
  h.tool {
    name = "consult_agents",
    description = "Ask Claude Code, Codex and/or Antigravity the same or different questions at the same time. They run read-only "
      .. "in this workspace with their own logins and return answers you must check yourself; a failed or timed-out "
      .. "side is reported, never hidden. Use for independent review or a second opinion, not for edits.",
    parameters = h.object({
      requests = { type = "array", minItems = 1, maxItems = 4, items = h.object({
        harness = { type = "string", enum = { "claude", "codex", "antigravity" } },
        prompt = { type = "string", maxLength = 32768 },
      }, { "harness", "prompt" }) },
      timeout_secs = { type = "integer", minimum = 10, maximum = 900 },
    }, { "requests" }),
    run = function(a, ctx)
      assert((ctx.depth or 0) == 0, "external agents are not nested")
      return host.external_agents(a.requests, a.timeout_secs or h.config.command_timeout_secs * 10)
    end,
  }
  h.command { name = "consult", description = "Claude Code と Codex に同時に相談",
    prompt = "Use consult_agents once to ask both claude and codex the following, each on its own, then compare their "
      .. "answers, check any claim against the files, and report agreements, disagreements and which side failed. Question: " }
end
