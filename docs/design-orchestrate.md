# Orchestrate: moderator, designer and implementer in one hrns session

Status: design, 2026-11-24. Implemented as the opt-in extension `orchestrate`.

## Goal

One hrns session keeps the main context with a moderator model, asks a second
model for a design, and hands the approved design to Codex to implement. The
moderator checks the result in the workspace itself before it reports.

The README shows this as a leading usage example:

| Role | Model | Route | Billing |
| --- | --- | --- | --- |
| Moderator (main context) | `claude-fable-5-2` | hrns Anthropic API connection | the monthly API credit included with Claude Max (linked Console organization) |
| Designer | `gemini-4-carbon` | Gemini API, called by hrns | Gemini API pay-as-you-go; no subscription route offers this model |
| Implementer | Codex (`codex exec`) | the user's own Codex login | ChatGPT subscription |

## Facts this design relies on (checked 2026-11-24, re-check before release)

- Claude Max includes monthly API credits ($100 on the $100 plan, $200 on the
  $200 plan). They cover the API, not interactive Claude Code. They are claimed
  by linking a Claude Console organization; an API key from that organization
  spends them. hrns already has an Anthropic API connection, so the moderator needs no new
  code, only that connection and the model id.
- Gemini 4 Carbon has no free tier and no subscription route that hrns can use.
  Gemini CLI stopped accepting Google AI Pro/Ultra logins, and Antigravity CLI
  (`agy`) lists no Carbon model on this machine. The Gemini API is
  therefore required. Third-party price listings: $2 input / $10 output per
  million tokens until 2026-11-30, $4 / $20 from 2026-12-01, cached input about
  $0.10 / $0.20. One design pass (about 40k input, 6k output) costs about
  $0.14 now and $0.28 after the change.
- Codex runs through `codex exec` with its own login, as `consult_agents` does
  today.

## Shape

Everything is opt-in and outside the core request (tests/request_shape.rs stays unchanged).

1. **Extension `orchestrate`** (`lua/orchestrate.lua`, Full only, `--access full`,
   enabled by `--extensions +orchestrate`). It owns its prompt text and adds
   two tools and one command.
2. **Tool `ask_designer`** `{prompt, context_paths?}`: hrns sends one
   `generateContent` request to the Gemini API for the configured designer model
   (default `gemini-4-carbon`). It includes the contents of up to 16 workspace
   files (each at most 64 KiB, total at most 256 KiB), read through the
   confined workspace. It returns `{status, text, usage:{input, cached, output},
   estimated_cost_usd}`. The designer has no tools and cannot touch the workspace.
3. **Tool `delegate_implementation`** `{instructions}`: hrns runs one
   `codex exec -s workspace-write --skip-git-repo-check --ephemeral` in the
   workspace root with the instructions on stdin. It has a timeout, and the
   child's process group is killed on timeout or cancel, as with external agents.
   It returns `{status, answer, changed_paths, diff_stat}`. Only one implementation
   runs at a time. Changes are not accepted automatically: the moderator must
   inspect the diff and run checks.
4. **Command `/orchestrate <goal>`**: a prompt that tells the moderator to
   - gather the needed context;
   - call `ask_designer` once;
   - review the design and settle open points itself;
   - call `delegate_implementation` with the settled design;
   - read the diff and run relevant checks;
   - send follow-up fixes to `delegate_implementation` at most twice;
   - report what changed, what was verified, and what each role cost.

## Credentials and authority

- **Gemini key**: `hrns control login-gemini` stores it in the hrns-control
  credential store (0600, same store as the Anthropic API key). The worker never
  receives the key. The Gemini request goes through the control broker like other
  model requests; the broker adds the key and enforces a per-run request budget
  (default 8 designer requests). `GEMINI_API_KEY` in the controller's environment
  is accepted as a fallback.
- **Designer output** is data. It is returned to the moderator and never executed.
- **Implementer** gets `workspace-write` only; it never gets wider authority than
  the parent. It is not available to children (`depth > 0`), headless task mode,
  or any access level below Full.
- **Results are truthful**: a missing CLI, a missing key, an HTTP error, a timeout
  or a non-zero exit is returned as such, and the moderator's report must say so.

## Config

New `Config` keys. They are emitted by `to_json` only when not the default.
- `designer_model` (default `gemini-4-carbon`)
- `designer_max_requests` (default 8)
- `implementer_timeout_secs` (default 1800, max 3600)

## Tests

- Rust unit tests:
  - request building for Gemini (file inclusion bounds, key never in the body
    the worker sees);
  - response parsing (text, usage, error kinds);
  - cost estimate.
- Rust tests with a fake `codex` script:
  - workspace-write argv;
  - stdin instructions;
  - timeout kills the process group;
  - changed paths and diff stat;
  - unavailable CLI.
- Integration test (`tests/`), with a fixture model, a fake Gemini endpoint
  (local HTTP) and a fake `codex`:
  - `/orchestrate` runs designer → implementer → check, in that order;
  - the final answer reports cost and verification.
- `tests/request_shape.rs` unchanged: the core request does not grow.

## README

A new first example under "Usage", "Moderated design and implementation". It shows:
- connecting the Anthropic API key from the linked Console organization;
- `hrns control login-gemini`;
- `hrns --model claude-fable-5-2 --extensions +orchestrate --access full`;
- `/orchestrate <goal>`;
- the cost table above, with the date the prices were checked.

## Roles and models (design accepted 2026-11-25)

Implemented in the opt-in `orchestrate` extension. The target workflow uses
Gemini 4 Carbon for design, Fable for design review and delivery, GPT-6.2 Sol
at low effort on the ultrafast tier for implementation, and GPT-6.2 Astra for
verification.

The verifier selects changed paths against the first implementation snapshot.
The diff stat for those paths reuses the existing Git inspection. Tracked files
are compared with HEAD, and untracked files are counted in full. The stat can
therefore include pre-existing edits on a path that changed during orchestration.
The snapshot stores bounded file receipts so hrns can track changes without
retaining original file contents.

### Config (flat keys, emitted by `to_json` only when not the default)

| Key | Default | Meaning |
| --- | --- | --- |
| `designer_model` | `gemini-4-carbon` | existing |
| `implementer_model` | empty (Codex's own default) | passed as `codex exec -m` |
| `implementer_effort` | empty | `low`, `medium`, `high`, `xhigh` or `max`; passed as `-c model_reasoning_effort="..."` |
| `implementer_service_tier` | empty | `default`, `priority` (alias `fast`) or `ultrafast`; passed as `-c service_tier="..."` |
| `verifier_harness` | `codex` | `codex`, `claude` or `antigravity` (its CLI `agy`) |
| `verifier_model` | empty | passed as `-m` (codex) or `--model` (claude) |
| `verifier_effort` | empty | as for the implementer; `--effort` for claude |
| `verifier_timeout_secs` | 900 | 10 to 3600 |

Values are validated when the config loads (model: ASCII letters, digits and
`-_.`, at most 128 bytes). hrns never passes free text to the harness command line.

### Tool `verify_implementation` `{goal, evidence?}`

Runs the verifier harness read-only in the workspace (`codex exec -s read-only`,
or `claude -p --permission-mode plan` with editing tools disallowed, as
`consult_agents` does). hrns builds the prompt: the goal, the moderator's
evidence text (for example test output), the changed paths and diff stat since
the session's first `delegate_implementation`, and a fixed instruction to review
the uncommitted changes against the goal, change nothing, name findings with
file and line, say what could not be checked, and end with one line
`VERDICT: PASS` or `VERDICT: FAIL`.

The goal must be non-empty and at most 8 KiB. Optional evidence is capped at
24 KiB. The constructed prompt goes through stdin.

It returns `{status, verdict, answer, harness, model, effort, elapsed_ms}`.
`verdict` is `pass`, `fail`, or `unknown` when the last line is missing or
malformed. Failed, cancelled, timed-out, and truncated runs also yield `unknown`
because a complete verdict could not be established. The answer is unverified
data and the moderator still performs its own inspection.

`delegate_implementation` gains the same reporting fields (`model`, `effort`,
`service_tier`) so the final report can name what each role actually used. An
empty key is reported as `harness default`.
Codex results from implementation, verification and consultation include `tokens_used` when the CLI reports a valid count, with no charge reported by a subscription harness.

### `/orchestrate`

1. Gather context, call `ask_designer` once.
2. Review the design (the moderator), settle open points.
3. `delegate_implementation` with the settled design.
4. Inspect the diff and run the relevant checks.
5. `verify_implementation` with the goal and the check output.
6. On `fail`, or on the moderator's own findings, delegate fixes at most twice,
   repeating 4 and 5.
7. Deliver: what changed, what was verified and by whom, what remains
   unverified, and each role's model, elapsed time and cost where known.

### Skill

`examples/skills/orchestrate/SKILL.md` carries the same procedure as a skill a
project can copy into `.skills/` and edit (with the `standard` extension
selected); roles stay in the config so a skill never names a credential or a
command line.

### Tests

- Config: each key's validation, non-default emission, defaults unchanged.
- argv: fake `codex` and `claude` scripts receive exactly the configured model,
  effort and tier flags, and none when the keys are empty; the verifier runs
  read-only.
- Verdict parsing: pass, fail, missing, malformed, extra text after the line.
- Integration (fixture model, fake Gemini endpoint, fake harnesses): design →
  implement → check → verify(fail) → fix → verify(pass) → report; the report
  names each role's model.
- `tests/request_shape.rs` unchanged.

Codex results also carry `billing` when `codex login status` tells it:
`subscription` (signed in with ChatGPT; no per-run charge is reported) or
`api_key` (pay-as-you-go; Codex returns no amount).

After a `fail` verdict the moderator verifies again once the findings are
addressed, whether by a delegated fix or by its own cleanup (at most three
verification calls). In the first real runs two of three `fail` verdicts (both
about untracked files left by the moderator's own checks) were cleaned up and
delivered without a second verification.

## Team (2026-12-10)

The fixed three roles became a configured team. `team` in the config lists up to 8 members, each with a
`role` (`plan`, `review`, `implement`), a `harness` (`gemini` through the control broker's designer grant,
`claude`, `codex`, `antigravity`) and model options; without it the built-in team is Gemini Carbon planning,
Claude Fable reviewing and Codex Sol (low, fast) implementing. The session's own model orchestrates.

- Rust: `src/runtime/team.rs` registers `host.team_members`, `host.team_start` and `host.team_poll`.
  `team_start` starts every task on its own thread; `team_poll` waits up to a second and returns one `agent`
  event per member whose status or newest output line changed (or every 3 s while running). The CLIs'
  newest output line comes from `external_agents::run_member`'s progress slot.
- Lua: `lua/orchestrate.lua` owns the `team` tool (polls and emits the events) and the `/team` command.
- Parallel implementers share the workspace. Each task names the paths it owns; the result lists the
  workspace's changed paths and any changed outside every owned path.
- Terminal: a live board above the status line while members run, then one history line per member.
  Web: a team board in the conversation; each member opens as its own column, side by side.
- Evidence: `tests/team.rs` (mock CLIs: progress events, two implementers at once, review verdict),
  `eval/test_native_tui_team.py` (PTY: live board and finished lines).
