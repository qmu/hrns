# hrns

A coding agent that fits in a single small binary. hrns is a Rust host with an embedded Lua agent loop: 8,812,704 bytes (8.40 MiB) on disk for the [Nov16 measured macOS Full build](eval/evidence/account-recovery-20261116/installation.json), with no runtime to install.

It runs as an interactive terminal agent on your laptop, or headless as a small worker in a container or on an edge device. Behaviour lives in Lua, so you can change the agent without rebuilding it. Given several independent tasks, its `subagents` tool runs one real hrns per directory at once, with one budget for the whole tree and credentials kept in the parent.

All five connected harnesses completed the November 19 frame-repair comparison. Each matched all 105 external cases. Four also preserved the protected files. [Five-harness results](eval/replan/connected-20261119-final-five/README.md)

Read the documentation in [Japanese](https://hrns.qmu.co.jp/) or [English](https://hrns.qmu.co.jp/en/).

> **Status: early (0.1.0).** hrns is a prototype for trusted operators. It runs commands and edits files **without asking for approval by default**, and it is not a sandbox for hostile code. Read [SECURITY.md](SECURITY.md) before relying on it.

## Quick start

Build from source using the steps below while releases transition to signed build provenance. For a release with provenance, run `sh install.sh` from a reviewed, fixed revision of this repository. On macOS arm64 and Linux arm64 the installer requires GitHub CLI with attestation support and verifies the checksum, signing workflow and release tag before replacing the executable. It keeps the previous binary as `hrns.prev`.

The terminal UI and the Web UI say when a newer release is out; they read the latest release tag from GitHub at most once a day. Set `HRNS_NO_UPDATE_CHECK=1` to turn that off. `-p` runs never check.

You need Rust 1.89 or later and a C compiler. Lua is compiled into the binary.

```sh
git clone https://github.com/qmu/hrns.git
cd hrns
cargo build --release --locked --features full

# Try it offline, with a canned model response and no account
mkdir -p /tmp/hrns-demo
target/release/hrns --root /tmp/hrns-demo --fixture examples/offline.json -p "smoke test"

# Open the terminal UI and enter /login to choose a provider
target/release/hrns --root /path/to/project
```

## Usage

Full can send the goal and screenshots of an allowed page to OpenAI with the opt-in [Computer use extension](docs/native-browser.md#computer-use).

### Moderated design and implementation

From the project directory, store the Anthropic API key from your linked Claude Console organization and the Gemini API key. Sign in to Codex with your own account before starting.

Save the role settings in `roles.json`.

```json
{
  "designer_model": "gemini-4-carbon",
  "implementer_model": "gpt-6.2-sol",
  "implementer_effort": "low",
  "implementer_service_tier": "ultrafast",
  "verifier_model": "gpt-6.2-astra"
}
```

```sh
hrns control login-anthropic
hrns control login-gemini
hrns --config roles.json --model claude-fable-5-2 --extensions +orchestrate --access full
```

In the terminal UI, choose the Anthropic connection with `/accounts` and enter `/orchestrate <goal>`. Fable reviews the design, delegates edits, inspects the diff, runs checks, and asks the read-only verifier to review the result. `/team <goal>` instead runs configured members at once — by default a Gemini Carbon planner, a Fable reviewer and parallel Sol 6.2 implementers — with live progress in the terminal and one Web column per member (see [Configuration](site/reference/config.md)).

| Role | Model and route | Billing (design reference, 2026-11-24) |
| --- | --- | --- |
| Moderator | Claude Fable 5.2 via the Anthropic API | Monthly API credit from Claude Max when the Console organization is linked |
| Designer | Gemini 4 Carbon via the Gemini API | Pay-as-you-go. Estimated USD per million input / cached / output tokens: 2 / 0.10 / 10 through November 30, then 4 / 0.20 / 20 |
| Implementer | GPT-6.2 Sol via local Codex | ChatGPT subscription |
| Verifier | GPT-6.2 Astra via local Codex in read-only mode | ChatGPT subscription |

### Other invocations

```sh
hrns --root PROJECT                       # terminal UI (core: five tools)
hrns --preset full --root PROJECT -p "fix this function and run the tests"   # one shot, no prompts
cat task.txt | hrns --root PROJECT -p     # prompt from stdin
hrns --root PROJECT --continue            # resume the saved task
hrns --root PROJECT --read-only -p "explain the architecture"
hrns --web --root PROJECT                 # local Web UI; open the private link shown in the terminal
hrns --web --root PROJECT --web-port 18311 --web-origin https://HOST:18311   # also reachable through a proxy you run (see ui/README.md)
```

For files containing very long lines, start a read-only session with `hrns --read-only --plugin /path/to/hrns/recipes/read_byte_pages.lua --root PROJECT`. This exposes byte offsets to the model so it can continue reading a clipped line.

Persistent sessions live under `.hrns/`. HRNS creates a local `.hrns/.gitignore` so an ordinary `git add .` skips session data. Existing ignore rules in that directory are preserved.

With `-p`, the final answer goes to stdout and progress to stderr. `--json` emits JSONL events, and failures exit non-zero. [Final-response guidance](eval/evidence/final-text-guidance-20261116/README.md) follows the offered completion tools; text-only closing does not direct unavailable tool calls. Run `hrns --help` for every option.

In the terminal UI, `Enter` sends, `Ctrl+J` adds a newline, `Esc` stops the run, and plain `exit` closes the UI. Type `/` to show command suggestions, keep typing to filter, and use the arrow keys and `Enter` to run a suggestion. Use `/help` for the full list. See [the terminal UI guide](site/guide/tui.md) and [the operations reference](docs/tui-operations.md).

## Connecting a model

| Route | Setup |
| --- | --- |
| ChatGPT plan | `hrns control login` for the legacy connection. In Full, enter `/login` and choose OpenAI to open the browser and add an account. Use `/accounts` to switch or reconnect. Full starts its broker automatically and pins the chosen account for that TUI. |
| Claude, API key | `hrns control login-anthropic` stores the key in the parent's auth store; `claude-*` models then use the Messages API directly. This is the light route: on five parallel subagents it peaked at 82-233 MiB. |
| Claude, no key | Enter `/login` and choose Anthropic to sign in through Claude Code. Use `/accounts` to reconnect. HRNS switches to the client's default model once Claude Code confirms sign-in. If sign-in expires or is cancelled, the previous selection stays active. hrns calls your own `claude` command and never reads Claude's credentials. It keeps one `claude` process per conversation in stream-json mode and sends only each turn's new tool results; recorded observations of this topology held about 300 MB per conversation (about 2 GB for a parent and five children). Streaming display is not supported on this route. |
| Chat Completions-compatible API | Set `HRNS_MODEL`, `HRNS_BASE_URL`, and `HRNS_API_KEY` or `HRNS_API_KEY_FILE`. Authenticated traffic must use HTTPS. Keyless local servers can use `http://127.0.0.1:8080/v1`. |

[Account recovery validation](eval/evidence/account-recovery-20261116/README.md) covers isolated ChatGPT profiles, live-client identity metadata and explicit reconnect actions. In Full's terminal UI, `/model` lets you choose a model and then a reasoning effort. Use `/model NAME:high` to set both directly. The picker uses bundled suggestions for supported connections without querying a live model list. A suggestion does not guarantee that your account can use the model; that is checked when you send a request.

If a saved model preference belongs to a different provider, the terminal UI can fall back to a compatible model without switching accounts. Explicit command-line or configuration-file model choices are not silently replaced.

## Editions

The same source builds three tiers. Choose the smallest one that does the job.

| | Minimum | Standard | Full |
| --- | --- | --- | --- |
| Read, write, edit, explicit command execution | ✓ | ✓ | ✓ |
| Search, git diff, skills, plans, compaction, memory, subagents, `apply_patch` | | ✓ | ✓ |
| Terminal UI, Web UI, built-in login and broker | | | ✓ |
| `hrns fan` (fan-out and fan-in) | | | ✓ |
| Job queue and daemon, pipelines, generating and deploying child agents, MCP server | | | ✓ |
| Undo of file changes (`/undo`, `hrns undo`), `/rewind` of the last request, images in requests (`@shot.png`), `hrns doctor` | | | ✓ |
| Opt-in: other MCP servers (`.mcp.json`, `~/.hrns/mcp.json`, Codex's `config.toml`; tools, images and prompts as `/mcp__…`; the tool list is kept so servers start only when called), `web_fetch` | | | ✓ |
| Scripting: `--stdin`, `--output-last-message`, `--append-system-prompt`, `--max-turns/-requests/-tokens` | ✓ | ✓ | ✓ |
| Claude Code `.claude/commands` and Codex `~/.codex/prompts` as slash commands | | | ✓ |
| Build flags | `--no-default-features` | none | `--features full` |

Sizes depend on build/profile and included features; see the [dated installed-payload measurement](eval/evidence/installed-payload-20261113/README.md). The table describes capabilities, not equal-feature size comparisons.

Add `--features http` to Minimum, or use `--no-default-features --features standard` for Standard, to choose between direct HTTP and a broker-only worker with no HTTP or TLS code. Packaged builds come from `scripts/package.py`; see [QUICKSTART.md](QUICKSTART.md) (Japanese).

## Extending with Lua

Plugins are plain Lua files using the public API:

```lua
hrns.tool {
  name = "project_check",
  description = "Run this project's Rust checks.",
  parameters = hrns.object({}),
  run = function()
    return host.exec({ "cargo", "check", "--locked" }, 60)
  end,
}
```

```sh
hrns --plugin ./project_check.lua --list-tools      # load one explicitly
hrns plugin install URL                             # install, pinned by hash
```

hrns never auto-runs Lua found in a project, and plugins are trusted code, not sandboxed. The status line can also be scripted, through `~/.config/hrns/statusline.lua`.

- [Lua API](docs/lua.md) and [example plugin](examples/plugin.lua)
- [Recipe book](docs/lua-recipes.md) ([Japanese](docs/lua-recipes.ja.md)) and [`recipes/`](recipes)
- [Plugin manager](docs/plugin-manager-design.md)

## Fan-out across machines

`hrns fan` runs a Lua worker per job, as coroutines on one poll loop, on this machine and over SSH. Results come back checked against a schema, one record per job. A Raspberry Pi Zero 2 W carried 100 workers that fetched and summarized 100 real URLs in 52 s, and 1000 workers that each made one real model call, 1000/1000 in 118 s, with under 15 MB of node memory; the model ran on the parent. See [docs/native-fan.md](docs/native-fan.md).

## Subagents

A parent asked to work in several directories calls `subagents`, which starts one real hrns per directory at the same time. Each child works only in its directory, can edit and run commands, and calls the model through the parent's inference broker. The broker serves the children concurrently and charges them to one budget for the tree. When every child has completed and no check failed, the parent's tools close and the run ends with the children's own reports. A child stops when its parent is gone. `delegate` runs one child process sequentially, and `subagent` runs a read-only research loop in the same process. See [docs/flagship-parity-design.md](docs/flagship-parity-design.md).

## How it compares

On November 19, the installed hrns core, Pi, OpenCode and Codex each passed the same frame repair with GPT-6.1-sol at medium effort. Claude Code used Sonnet 5.5, matched all 105 cases, and changed a protected test file. Each product ran once. hrns used 21,959 input and output tokens, and Pi used 30,062. [Per-product time, usage and generated regression tests](eval/replan/connected-20261119-final-five/README.md)

On November 18, hrns core and Codex both passed all 235 external cases across two Rust repairs. OpenCode, Pi and Claude Code could not complete the comparison because of model access, quota or authentication. A separate four-trial comparison of two hrns builds retained all 235 passes and measured 176.7 seconds for the older build and 122.0 seconds for the improved build. Each build attempted each task once. [Five-product results](eval/replan/five-products-20261118/README.md) · [Before-and-after trials](eval/replan/summary-before-after-20261118/README.md)

The overall ranking across the nine axes remains open.
Real-model deliveries, fixed-response integration checks and resource observations answer different questions.
The [evaluation contract](docs/evaluation-review-20261111.md) defines the nine axes;
[the current comparison method](docs/token-efficiency-evaluation-v2-20261116.md) separates
same-model hrns/Pi/OpenCode/Codex trials from Claude Code-inclusive product comparisons.
A [single registered current-connection check](eval/evidence/current-connection-readiness-20261116/README.md)
returned a provider usage limit with unknown usage on the old connection. A [fresh selected-account campaign](eval/evidence/native-selected-run-20261117/README.md)
served four calls but stopped after its first inconclusive native-evidence result; 59 slots remain unexercised. The [corrected registration closed](eval/evidence/native-selected-v2-run-20261117/README.md) after a relay disconnect: 46/60 executed, 32 accepted, 13 rejected, 1 inconclusive and 14 unexercised; 2,313,336 known tokens, no unresolved reservation. Two full repetitions are retained; no complete-comparison rank. A [new explicit-protocol campaign](eval/evidence/four-client-protocol-v5-run-20261117/README.md) closed at 11/20 after a transient provider503: 6 accepted, 4 rejected, 1 inconclusive, 9 unexercised; 775,855 known tokens plus 1,178,000 unresolved reserved tokens. It is separate from the old task versions.

| Axis | What the evidence establishes | What remains |
| --- | --- | --- |
| Safety | [Selected parent/child boundaries and unknown-usage recovery](eval/evidence/native-scoped-fan-resume-guidance-20261115/README.md); [Full budget-partial exit repair](eval/evidence/local-token-stop-20261116/README.md) | Matched attack/legitimate-operation comparisons; no overall safety rank |
| Execution | [Four-client real pilot](eval/evidence/four-client-coding-pilot-20261114/README.md): every client accepted 2/2 public tasks | Varied tasks and repetitions; two exposed tasks do not establish broad quality |
| Persistence | [Restarted six-node original recall](eval/evidence/concise-history-integration-20261116/README.md) passes supplied-response Standard/Full; [real memory trial](eval/evidence/native-memory-summary-budget-run-20261115/conclusion.md) was rejected for missing required retrieval; an [opt-in receipt policy](eval/evidence/required-tool-receipts-20261116/README.md) now checks parent-selected operational evidence | Autonomous verified recall and useful multi-day/week goal work |
| Parallelism | [One-host window study](eval/evidence/native-concurrency-curve-run-20261116/README.md): only window 100 accepted all 1,000 supplied-response workflows, 117.639s against 120s; other windows failed | Reliable margin, matched speedup and quality-preserving real-agent scale |
| Token efficiency | [Protocol-v5 balanced prefix](eval/evidence/four-client-protocol-v5-run-20261117/README.md): TTL all4 accepted; hrns 44,100, Pi 20,588, OpenCode 47,655, Codex 210,636 tokens. [Raw input attribution](eval/evidence/protocol-v5-first-eight-attribution-20261117/README.md): 55.6% of hrns input is tool definitions across TTL/frame | Only one equally accepted task; hrns frame fails. Incomplete campaign, quality-preserving input reduction and broader comparisons remain |
| Elasticity | [Full Pi control v2](eval/evidence/pi-history-proc-v2-20261116/README.md): 2/2 fixed-response cells complete under 64/128 MiB address-space caps, observed HWM 15–16 MiB. [Older study](eval/evidence/pi-history-proc-20261116/README.md) remains 1/4 accepted; fixture accounting differs | Comparable accepted-quality/resource curves including parent and transport costs |
| Extensibility | [Cross-client request/read-policy extensions](eval/evidence/context-extension-20261113/README.md); [real autonomous fan-help workflow](eval/evidence/fan-discovery-run-20261117/README.md); [scoped browser snapshots](eval/evidence/scoped-browser-snapshot-20261116/README.md); [eight-range read metadata through compaction](eval/evidence/eight-range-compaction-20261117/README.md) | Broader autonomous help/scope selection, comparative browser tasks and maintenance effort |
| Compatibility | [Four-client live OpenAI pilot](eval/evidence/four-client-coding-pilot-20261114/README.md); [real native Anthropic file loop](eval/evidence/native-live-full-20261114/README.md); [account recovery controls](eval/evidence/account-recovery-20261116/README.md) | Wider model/authority/compaction matrix and real second-account sign-in; Codex pilot uses a restricted common-MCP profile |
| Lightweightness | [Nov 17 source refresh](docs/reports/weekly/source-footprint-20261117.md): hrns 48,392–56,947; Pi 107,828–108,359; OpenCode 289,707; Codex 975,782–976,417 lines. [Dated package/RSS observations](eval/evidence/installed-payload-20261113/README.md) | Primary upper bound grew 97 lines since Nov 16; pinned peer releases, source-boundary/feature differences and external dependencies prevent an overall rank; Claude Code source unavailable |

The [Japanese historical efficiency audit](docs/token-efficiency-history-20261117.md) separates older task-worker wins, optional Full improvements and current default-Full comparisons; a same-condition temporal regression has not been established. [Self-authored test diagnosis](eval/evidence/self-authored-test-diagnosis-20261117/README.md) found incorrect added expectations behind repeated local failures; failed-command advice now checks expectations against the task while preserving required tests. Its measured quality/token effect remains open.

### Improvement and evaluation priorities

1. **Reduce input cost without losing quality.** The [explicit-protocol A/B](eval/evidence/full-guidance-protocol-v2-run-20261117/README.md) closed at12/20 on a relay ECONNRESET, with783,181 known tokens and no unresolved reservation. Its completed first repetition has baseline5/5 accepted at289,943 tokens versus concise3/5 at408,389; concise is not promoted. [Offline relay controls](eval/evidence/native-relay-diagnostics-20261117/README.md) pass41 supplied requests and distinguish injected failures; the original reset remains unreproduced. The [stable-routing trial](eval/evidence/full-stable-protocol-v3-run-20261117/README.md) stops at1/20 on a non-reused connection reset; the candidate remains unexercised, with277,172 settled tokens and no unresolved usage. The [prospective guidance replication](eval/evidence/full-guidance-ab-v2-run-20261117/README.md) stopped after one of20 cells on an explicit streamed request error:569,940 known tokens plus1,178,000 unresolved reserved tokens,19 unexercised. The earlier stopped trial remains retained; neither establishes savings or default promotion. A [single real fan-help workflow](eval/evidence/fan-discovery-run-20261117/README.md) subsequently passed: the model chose detailed help, completed three deterministic jobs and used26,678 known parent tokens with no unresolved reservation. This is a parent-feature observation, not a saving comparison. The [integration plan](docs/full-guidance-integration-next-20261117.md) retains coding quality and broader discovery/product compatibility gates.
2. **Separate quality from verification failures.** [Prospective acceptance v3](eval/evidence/functional-reporting-v3-20261117/README.md) reports independent functionality, protected inputs and source-bound self-verification separately; missing functional evidence is unknown. The closed four-client campaign is unchanged. Opaque combined-shell verification remains a cross-frontend method limitation. A [separate prospective protocol](docs/coding-evaluation-protocol-v2-20261117.md) makes byte-preserved files and new-test placement explicit, with all original functional cases retained. [Integrated volume grading](eval/evidence/integrated-volume-grading-20261117/README.md) passes ten reference/tamper controls. [Approved Docker recovery](eval/evidence/docker-recovery-20261117/README.md) restores host bind and the four-client supplied-response chain on one family; the original unrelated container is running again. No live scores change. [Bounded output-rejection diagnostics](eval/evidence/finalized-output-diagnostics-20261117/README.md) distinguish future collector failures without relaxing acceptance or exposing provider content; the original rejected item remains unknown.
3. **Prove the remaining axes at their actual scope.** Multiweek useful work requires real goals and independent acceptance, not a cron loop. Claims about 100–1,000 agents need quality, speedup and whole-tree resource accounting. Safety, extensions and compatibility need matched controls; low-level passing checks alone cannot establish comparative leadership.

The [full development history](BENCHMARK_HISTORY.md) preserves prior measurements, failures and
implementation notes. [Weekly reports](docs/reports/weekly/README.md) are dated snapshots, not current rankings.
No historical result is regraded by this summary.

## Security

- **Default permissions:** TUI, one-shot, RPC and Web sessions default to `hermetic`. Approval is a separate, opt-in policy. Full builds and presets do not grant `--access full`.
- **Local commands:** hermetic execution requires the platform boundary or an isolated executor. `--access workspace` uses a separate boundary on macOS and the hermetic boundary on Linux. Explicit `--access full` gives commands the operator's filesystem and network access. Both `--no-exec` and `--read-only` disable commands. Use `--read-only` to prevent file-tool writes as well.
- **Credentials:** keep them in the parent and outside the workspace. Avoid shared `/tmp` on macOS. See [SECURITY.md](SECURITY.md) for the access of full commands and same-user processes.
- **Model traffic:** repository text the model reads is sent to the provider you selected.
- **Not yet validated:** the Docker executor has not been validated against hostile code.

See [SECURITY.md](SECURITY.md) for the trust boundaries and open issues.

## Current limitations

- Full v1 acceptance is incomplete: distributed ownership, a default workspace size limit, real cloud accounts and whole-system cost and quality on physical devices are still unverified.
- Multi-host daemon handover is not implemented.
- Token budgets are checked before each request, so the last request can overshoot. They are not a strict billing limit.
- Compaction is lossy.
- Undo puts back write/edit changes, and command changes to text files in a small workspace (up to about 5,000 entries and 4 MiB of text); larger ones are named, not restored. `/rewind` takes the last request off the conversation.
- A root AGENTS.md is always read (up to 4 KiB); nested AGENTS.md, and a CLAUDE.md without AGENTS.md, need `--extensions +project`.
- Prebuilt releases cover macOS arm64 and Linux arm64 only; build from source elsewhere.

## Development

```sh
cargo test --no-default-features   # Minimum
cargo test                         # Standard
cargo test --all-features          # Full
```

Run these one after another, because concurrent builds can replace the executable under test. CI runs all three and never calls a real model, so passing tests do not measure coding ability.

- [`site/`](site): the plggpress documentation site. In that directory, run `npm ci`, then `npm run dev` for Japanese or `SITE_LOCALE=en npm run dev` for English. `npm run build` builds both editions and checks content links.
- [docs/README.md](docs/README.md): documentation map and where code belongs
- [AGENTS.md](AGENTS.md): rules for working on this repository
- `eval/test_native_*.py`: terminal UI, Web, queue and deployment checks. Python is used only for tests and build helpers, never at product runtime.

## License

[MIT](LICENSE)
