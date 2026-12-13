# Lightweight harness decisions

The goal is reliable control with small local resource use. Public documentation
suggests useful patterns; it does not establish parity with the products below.
These are design inputs, not an exhaustive source-code or security audit.

| Public approach | hrns decision |
| --- | --- |
| [Claude Code's gather/action/verify loop](https://code.claude.com/docs/en/how-claude-code-works) | Bounded tool loop; verification through explicit tools and tracked work, independent of UI |
| [Anthropic context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) | Load files and skills on demand; bounded notes; compact old exchanges; focused child contexts |
| [Long-running agent harnesses](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) | Persist progress and unresolved work; incomplete plans delay finalization; model-declared evidence still needs checking |
| [Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform) | Separate model/tool/state control from presentation; headless operation is the whole product |
| [Prompt caching](https://developers.openai.com/cookbook/examples/prompt_caching_201) | Sort tool schemas, preserve stable conversation prefixes and append changed context |
| [OpenCode compaction](https://opencode.ai/v2/docs/compaction) | Preserve recent complete exchanges; one overflow recovery attempt; do not endlessly summarize fixed oversized context |
| [OpenCode agents](https://opencode.ai/v2/docs/agents) | Restricted read-only investigation child; no recursive spawning or parallel runtime overhead |
| [DeepSeek agent loop](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/core/agent-loop/README.md) | Record intent before side effects and result before next inference; never blindly replay uncertain effects |
| [Pi agent package](https://github.com/earendil-works/pi/blob/main/packages/agent/README.md) | Small core with tool/request/finish hooks; extension policy in Lua |

## Cost decisions

One process, one Lua VM, synchronous HTTP and sequential subagents avoid a worker
pool, async runtime and UI dependencies. Long outputs are paged from bounded local
artifacts. No database, tokenizer or vector index is required. This trades latency
and concurrent exploration for predictable local resource use.

Standard is a set of Lua modules over the same host primitives as Minimum.
Removing features must not remove security checks. TLS, JSON and Lua interoperability
use maintained libraries; no custom cryptography or HTTP/TLS parser.

The current provider is a Chat Completions adapter. Other provider-native protocols,
streaming and concurrent subagents are separate extensions, not silently emulated.

## Why Lua

Lua offers text deployment and a mature small interpreter through
[mlua](https://docs.rs/mlua/0.11.6/mlua/).
[Rhai](https://rhai.rs/book/about/features.html) is a plausible Rust-native alternative;
[Luau](https://luau.org/sandbox/) offers a more specifically sandbox-oriented language
environment. [Rune](https://github.com/rune-rs/rune) and
[QuickJS bindings](https://github.com/DelSkayn/rquickjs) are further candidates.
This is not a size benchmark: compare actual binaries, RSS, cold start, cancellation,
memory limits and maintenance before selecting another runtime.

Wasm permits multiple source languages only where toolchains can target the chosen
ABI and imports. It is not automatic support for arbitrary language/library code.
A Wasm host and capability ABI would add implementation and maintenance cost.
Lua remains the first implementation; neither VM choice replaces OS isolation.

## Quality evaluation still required

Fixture tests check control behavior, not intelligence. A meaningful comparison
must hold model, task, input context, budgets and tool privileges constant; measure
held-out test success, incorrect completion, recovery, API requests/tokens, elapsed
time and peak memory. Include interrupted edits, long outputs, context overflow,
prompt injection and credential-exfiltration attempts.

Run both real Raspberry Pi Zero 2 W measurements and isolated Linux container
measurements. ARM64 container success alone is not evidence of physical-board
performance. No claim of matching Claude Code, Codex, DeepSeek Harness, OpenCode
or Pi is made before that evaluation.

Live Lua reload is not implemented yet. The user explicitly added live hot
swapping and a self-improvement/dogfooding loop to the completion scope on
2026-10-22; the next-cycle plan records its requirements. The security constraints and candidate
transactional switch design are recorded in [SECURITY.md](../SECURITY.md).
