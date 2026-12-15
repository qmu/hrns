# Three tiers: Minimum, Standard, Full (2026-10-24)

Authoritative correction: [product-requirements.md](product-requirements.md) cites
the user's original three-tier instructions and current explicit TUI requirement.
Full must start as an interactive coding agent without `-p` or manual broker setup.
Web workflow visualization/editing remains required alongside that terminal UI.

2026-10-26 user requirement: all product tiers, including Full parent and UI, must
eliminate Python runtime dependencies and use Rust with embedded Lua. Python is
permitted only for evaluation, testing and build helpers. Earlier references below
to separate Python processes describe the interim implementation, not the target.
See [native product migration](history/native-product-migration.md) for acceptance criteria.

> **Status (2026-11-04).** The tier definitions below stand. These parts no longer match the code: `lua/full/`
> does not exist, Full's UI is a native TUI in the main process rather than a separate process, `run_pi_live.py`
> is gone, and the `resources` module is Full-only. Standard and Full select the `source_gate` and `coding_tools` plugins by default.
> Truthful-completion behaviour is selected by the profile policy.

2026-11-17 authority update: the current default for direct sessions is `--access hermetic`.
`--access full` enables ordinary user commands for a direct TUI, `-p`, or `--rpc` session.
Tasks, fan agents, queue jobs, and Web workers remain hermetic. The `workspace` level
is planned for M4 and is currently rejected. These levels do not change the three
Cargo feature tiers or Standard's common Lua API.

User direction (2026-10-24): three product tiers instead of two.

| Tier | What it is | Build | Memory point (measured) |
| --- | --- | --- | --- |
| **Minimum** | Nothing beyond the bounded child loop: Rust worker, core Lua API, no optional modules. Independently useful as a leaf worker. | `--no-default-features` (+ `native-control` where the controller is needed) | 2.5 MiB base worker |
| **Standard** | A coding agent of a defined level, **headless, no UI**: compaction, boost/resource levels, subagent, workflow, live modules, parent artifacts, memory. Everything is Lua over the common API. | `--features standard` (today's default) | 3.4-4.0 MiB worker on the Pi at 24-48 KiB working sets; 4-9 MiB process tree on the Docker host |
| **Full** (name provisional) | **UI + the basics of a modern coding agent + the fleet parent**: a parent agent that pulls, customizes and writes the Lua plugins a target needs, deploys purpose-specialized lightweight clones of itself to Pi clusters, x86 clusters or Docker, runs always-on and redundantly, and checks in with its children on a schedule. | new feature `full` (Rust) + `lua/full/*` + a separate UI process | target: parent ≤ 16 MiB resident without the UI; clones at Standard or Minimum size |

Minimum and Standard keep their current contracts. Full is additive: nothing it
needs may widen the Minimum/Standard API, and a Full parent must be able to run
Standard or Minimum clones unchanged.

| Capability | Minimum | Standard | Full |
| --- | --- | --- | --- |
| [Agent Skills](../site/en/extend/skills.md) | Unavailable | Direct headless opt-in with `--extensions +skills` | TUI and Web by default, direct headless opt-in with `--extensions +skills` |

Standard and Full can disable either default plugin with `--extensions -source_gate` or
`--extensions -coding_tools`. An absolute extension list selects the listed plugins.
In a Standard or Full build, `--preset minimum --extensions +source_gate,+verify`
opts into source checks and verification advice.

## What "basics of a modern coding agent" means for Full

Measured against OpenCode 2.1.1 and Codex 0.163.0 on the same model
(`frontend-memory-compare-interpretation-1.json`), the outcome gap on the
working-set family is already closed at Standard; the feature gap is:

1. Interactive session: a conversation that persists across turns, with
   resume, cancel and steer, instead of one `-p` invocation. Sessions are
   files under the parent's state directory (parent-selected memory stays).
2. Project context: rules/instructions file loading (AGENTS.md-style), a
   file-tree summary within the resource level's prefetch budget, and a
   change ledger the UI can show.
3. Tooling: edit/apply-patch, search, run with streaming output, and the
   existing inspection API as the "what is this process doing" view.
4. Optional interaction policy: corpd or an explicitly installed Lua plugin may
   request human action and use the UI to receive it. The harness defaults to
   hermetic access / auto approve and does not require approval for ordinary work.
   Rust enforces explicit invocation bounds without adding a confirmation wait.
5. Fleet parent (below).

Policy belongs in Lua over the common API; Rust supplies bounded system surfaces
and the Full terminal UI. The original assistant proposal of “No TUI in Rust” was
not the user's tier requirement. Full-only interface code must not burden the
headless Minimum/Standard children.

## UI

Current native implementation: `hrns --web --root DIR` serves the embedded page
from the Full Rust binary and starts the same worker/controller as the TUI.
Sessions, workflow editing and native pipeline reports no longer need Python.
See [UI operations and remaining scope](../ui/README.md). The original roadmap
below includes fleet management that is not yet implemented in the native UI.

- A separate process, not a feature of the worker. First form: a local web
  page served by the parent's control socket (the existing `hrns-control`
  mechanism is the only path to credentials and budgets, so the UI attaches
  to it rather than to workers).
- Talks a small JSON protocol: sessions, turns, approvals, fleet view
  (hosts, clones, their resource level, last check-in, budget use).
- Must work with the parent on the Mac and clones on the Pi; the UI never
  reaches a clone directly.

## Fleet parent

**Target description → plugin set → clone.** A target is described once
(arch, available memory, exec available or not, network reach, purpose).
The parent chooses the resource level from the measured planning rule
(`2.5 MiB + 35 KiB per KiB of working set`, `capacity ≈ (context − 14 KiB) /
working set`), selects the Lua modules the purpose needs (and no others),
customizes or writes missing ones through the public inspection/live-module
API (the trial-11 path: Minimum parent creating Standard capability), and
packages a clone with `scripts/package.py` semantics: pinned worker binary,
chosen Lua set, config with `resource_level`, `context_bytes`,
`max_tool_calls`, budgets.

**Deployment backends** are plugins too: SSH stdio (what `run_pi_live.py`
does today), Docker (what the evaluation harness does), and a plain local
process. Each backend exposes the same four verbs: place, start, check, stop.
Credentials never travel; clones talk to the model only through the parent's
controller/gateway, as in every registered evaluation.

**Always-on and redundant.** An always-on parent is a loop plugin: wake on a
timer or a message, check children, act, sleep. Redundancy is two parents
with a lease on the shared state directory (a file lease with expiry; the
holder acts, the other watches and takes over on expiry). State is the
sessions/ledger/fleet files, so takeover is a restart with the same memory.
This is the "live activation with preserved memory/budgets" dogfood target
applied to the parent itself.

**Periodic child check-in.** Children are not daemons: a check-in is the
parent starting a bounded child invocation with the child's selected memory
(its last handoff plus the new task), reading its honest handoff, and
updating the ledger. That keeps the child at Standard size and keeps every
inference bounded and registered. Cadence and budget per child are fleet
config, shown in the UI.

## Boundaries that do not move

- Default full access / auto approve: no mandatory human confirmation in the
  harness. corpd or explicitly installed Lua plugins own interaction policy.
  Credentials stay in the parent; clones respect explicit parent restrictions.
- Minimal Rust: one optional socket surface for the UI; everything else Lua.
- Bounded resources/authority: every clone carries request/token/byte bounds;
  the parent's own loop has a per-wake budget.
- Truthful results: fleet status is read from handoffs and receipts, never
  inferred; a clone that did not report is "unknown", not "idle".

## Order of work

1. Name and carve the tier: Cargo feature `full`, `lua/full/` directory,
   package profile `full`; Standard/Minimum tests unchanged.
2. Sessions + project context as Lua modules, tested offline; approval policies
   remain explicitly selected optional plugins.
3. UI process over the control socket (sessions, inspection view, and interaction
   requested by optional policies).
4. Fleet parent: target description, plugin selection, clone packaging,
   backends (local, Docker, SSH), ledger.
5. Always-on loop plugin and the two-parent lease; check-in cadence.
6. Registered evaluations: one clone per backend on a small suite; parent
   resident memory measured with the same sidecar sampler; Pi cluster of two
   nodes as the physical milestone.

## Status (2026-10-24, later)

Full step 1 is in: Cargo feature `full`, preset `full` (Standard plus the `resources`
and `decide` Lua modules), parent-granted `elastic` ceilings re-validated by Rust per
request, `on_length` / `after_response` hooks, and recipe plugins in `recipes/`.
API and recipes: [lua-recipes.md](lua-recipes.md) / [lua-recipes.ja.md](lua-recipes.ja.md).
Full uses a native TUI on ordinary startup and native `hrns --web` for sessions,
workflow/pipeline editing, recorded-result graphs and queue submission. Native
Rust deployment and embedded Lua policy select per-step models, presets, memory
and plugins for local/Docker/SSH children. `--daemon` owns the durable always-on
queue, with same-host standby takeover and truthful unknown interrupted jobs.
Confirmation is optional Lua policy (`recipes/approval_gate.lua`); full access and
auto approve remain the default. The replaced Python fleet parent has been removed.
Full's `project` extension loads bounded root and nested `AGENTS.md` previews into
the current session prompt, labels each nested file's subtree, and refreshes the
snapshot on resume. A truncated listing or file is marked incomplete so the agent
must inspect the target directory before editing. Minimum/Standard do not load
this extra project scan by default.
Cross-host distributed ownership and generated-cloud runtime repair remain open.

## Plugin bundles

The build determines available code. A bundle selects modules and defaults within that build.
`--profile core` still selects the request format. Choose either `--preset` or `--bundle NAME|PATH`.
Full defaults to `web` under `--web`, `full` in the interactive terminal and `standard` for headless
prompts. An explicit bundle takes precedence over `HRNS_BUNDLE` and the config key `bundle`.

Use `hrns bundle list`, `hrns bundle show NAME --json` or `hrns bundle validate --file PATH`.
The count before `plugins` is the headless plan. `available` counts selectable Lua extensions
in the edition, including defaults. `surface` names the declared native UI. In JSON, `plugins`
and `ordered_modules` describe the headless plan, while `ui_plugins` projects the interactive
worker, including steering and eligible skills. `available_plugins` follows the edition's feature
requirements plus explicitly selected extensions. The installed build and service gates still apply.

| Bundle | Default selectable Lua extensions loaded by writable `-p` with exec | Surface | Other defaults |
| --- | --- | --- | --- |
| minimum | None | None | Core policies |
| standard | source_gate, coding_tools, compaction | None | Root pacing and rich compaction, live model tools |
| full | Same as Standard | tui | Full-only opt-ins including todo and broker, all-depth pacing and rich compaction, Full delegation |
| web | Same as Standard | web | Full policies and opt-ins, conditional flow |

`conditional_plugins` shows the defaults before explicit selectors. The Standard family adds
`standard` for read-only or no-exec requests unless the exec schema is preserved for no-exec.
Only the default Web selection automatically adds `flow` for a changed Web workflow.
Custom bundles replace inherited surface declarations with `"surfaces":["tui","web"]` or
`"surfaces":[]`. These declarations neither start nor restrict an interface. Use `--web` to start
Web and select `+flow` explicitly for a custom bundle that needs workflows.

Save this example as `~/.config/hrns/bundles/edge-verify.json` on a Standard or Full build.

```json
{"schema_version":1,"name":"edge-verify","extends":"minimum",
 "plugins":["+compaction","+source_gate","+verify"]}
```

Names use 1–48 lowercase ASCII letters, digits, underscores or hyphens and start with a letter
or digit. The name must match the filename. Each of up to four custom ancestors including the
leaf is limited to 16 KiB. Named parents come from the user directory. An explicit file selects
only the leaf. The loader opens each directory relative to the preceding descriptor, refuses
symlinks and checks ownership and write permissions. Workspace files are never auto-discovered.

Apply signed additions/removals in order, or replace the selection with bare IDs. Use
`["none","+compaction"]` to reset before adding. CLI extension choices apply last. The fixed
kernel remains. The `modules` array applies signed policy selectors in order after the same
layer’s legacy `policies` entries. For example, extending Standard with
`"modules":["+compaction.pace_all","-core.iteration_yield"]` changes pacing for tasks and
disables iteration yield. Selecting a scope replaces the other scope. Removing the active
scope leaves that policy off. Plugin resets only affect Lua extension selection.

The resolver folds inherited selectors into `enabled_modules` (shown as `modules` in the list)
and derives the read-only Lua `hrns.policy` view. A policy module can be selected even when
its Lua chunk is conditional. It cannot load that chunk, grant operations or relax task limits.
Tasks always get `tools.task_sleep_limit`, including Minimum. Full replaces Standard’s
`compaction.pace_root` and `compaction.rich_root` with their `_all` variants, enables
`subagent.full` and removes `live.model_tools`. Web inherits those modules.

Optional `disclosure` maps plugin IDs to `eager` or `deferred`.
Explicit `ceilings` keys are `max_eager_tools`, `max_eager_tool_bytes` and
`max_system_prompt_bytes`, capped at 24, 16384 and 12288. Task bookkeeping and automatic
list/search disclosure retain their allowances unless the bundle sets that particular ceiling.
Limits apply after request hooks. Bundles cannot disable the child task sleep limit.
Explicit bundles take precedence over saved UI extension preferences.

Workflow discovery indexes registered deferred tools after registration. Native history and
stable interfaces keep the same schema set and dispatch through the guarded proxy. MCP skill
approval remains separate. The session snapshot records the resolved plan for inspection and
schema compatibility. A disabled exec may retain its old schema but execution remains disabled.
UI workers receive current selections through the launch pipe and resolve them under current
restrictions. Session approvals require a matching launch context and a live lease. A stored nonce carries input only. The preserved-exec load-record case now starts
a real fixture session before `--continue --no-exec`. The other load records are unchanged.
