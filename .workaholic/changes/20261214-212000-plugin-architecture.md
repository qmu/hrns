---
title: Rebuild hrns on plugin basic forms; add Skills over MCP and MCP context economy
status: done
---
## Why

User goal (2026-12-14):
- Support Skills over MCP (SEP-2640).
- Keep context small with many MCP servers.
- Evolve the TUI and Web UI.
- Refactor so each Lua extension is a plugin (or a plugin module), and Minimum, Standard, Full and Web differ
  mainly by which plugins are enabled, with custom states in between.
- Re-question the principles: lightness, minimality, speed, stability, parallelism, extensibility.
- Re-derive every ad hoc mechanism from its basic form.
- Security first.

Binding user decision: MCP-served skills always need approval. Headless runs may use only pre-approved
(content-bound) skills and never wait for a human.

Process: Gemini 4 Carbon (High) designs, GPT-6.3 Astra reviews, the lead (Opus) plans and integrates, and
GPT-6.2 Sol (Fast) implements in parallel.

## Decisions

- Carbon's design v1 was reviewed by Astra, who returned "redesign".
- The lead accepted the factual corrections and fixed the decisions in `.relay/lead-decisions.md`:
  - Six basic forms: Plugin, Contribution, Capability+Grant, Profile, Origin+Identity and Approval. The session
    plan, catalogue and budget ledger are derived from them.
  - Built-in and locked Lua plugins are trusted code. Authority is enforced at Rust dispatch, not by a Lua proxy.
  - One Rust authorization function covers every child launch path.
  - MCP skills need content-bound approval covering all declared files. Dynamic skills are declined, and headless
    runs fail fast.
  - One Rust dispatch for all MCP operations.
  - Phases in this order: freeze contracts, authorization boundary, MCP context economy, Skills over MCP with the
    approval UI, rebuilding built-in Lua, third-party isolation.
- Phase 1 (done, no behaviour change): `src/forms` defines the six forms. The loader records every Lua source it
  runs in `hrns._load_record`. A pure resolver reproduces that order exactly on every golden case: 6 in Minimum,
  21 in Standard, 30 in Full.
- Astra returned "no-go" on the Phase 2 design v3. Phase 2 is now split into slices:
  - 2A: MCP origin and single dispatch.
  - 2B: approvals.
  - 2C: child authority.
  Phase 3 follows 2A, and Phase 4 follows 2B (lead decision 8).
- Lead decision 9: small increments, each implemented test-first, verified by the lead outside any sandbox and
  reviewed by Astra (reasoning effort low, at the user's request). From P5-4 the user moved implementation from
  Sol to Astra 6.3.
- 2A: every MCP text is escaped and tagged, schemas are bounded, one Rust dispatcher owns every MCP operation,
  origins are (server, connection digest), and cross-origin data needs an explicit user mention. A connection
  manager bounds slots (64 configured, 16 active), process groups and frame size.
- Phase 3: adaptive disclosure. Up to 10 tools and 3,072 B are shown eagerly; above that the prefix is frozen and
  the model uses `mcp_search` and `mcp_call`. `/mcp` views in TUI and Web.
- 2B: per-entry OAuth logins, so one Slack connector can hold several workspaces. A content-bound approval store
  (`hrns approvals`, TUI `/approvals`, Web dialogs) gates workspace MCP servers.
- Phase 4: Skills over MCP (`io.modelcontextprotocol/skills`): discovery, catalogue, sha256 and size verification
  of every file, approval before activation, immediate "unavailable" in headless runs without prior approval.
- Agent Skills conformance: YAML colon fallback added. User-over-project precedence is kept on purpose (user
  decision), so a cloned repository cannot shadow a user skill.
- Phase 5: the resolver's SessionPlan drives the live loader; a typed policy table replaces `host.coding_agent`
  and `host.preset`; `lua/tools.lua` is split into `tools`, `source_gate` and `coding_tools`; tool disclosure is
  one Catalogue mechanism; workers get the parent's plan over a confined channel and a saved plan or nonce is
  never an authorization basis; `--bundle NAME|PATH` selects built-in (minimum, standard, full, web) or custom
  JSON bundles, with parent and task constraints re-applied after resolution.
- Slice 2C (child authority as its own slice) is deferred: worker re-authorization landed in P5-5.

## Verification

- Phase 1: `cargo test` passed in Minimum, Standard only, default and Full, run one after another, with 0
  failures (228, 463, 481 and 1,339 tests). The request-shape fixtures and Cargo files are unchanged.
- Final (be0c8af), outside any sandbox, one configuration after another: Minimum 244, Standard only 489, default
  507, Full 1,532 tests, 0 failures. `eval/test_native_web.py` 87, `test_native_web_conversation.py` 17,
  `test_native_skills.py` 9, `test_native_bundles_ui.py` 4 and `test_native_replan_request_shape.py` pass. The 14
  request-shape fixtures are byte-identical to main. `test_native_tui_composer.py` fails only
  `test_ctrl_o_opens_the_tool_history`, which also fails on main.
- Turn-1 MCP tool bytes in Full: 0 servers 2,382 -> 1,809 B; 1 server 10,802 -> 3,135 B; 10 or 50 servers
  69,742 -> 3,135 B.

## Follow-ups

- `test_ctrl_o_opens_the_tool_history` (TUI) fails on main as well.
- `runtime::tests::turn_provenance_steering_is_rewound_with_its_request_after_reload` failed once under full load
  and passed on every rerun; likely timing.
- Third-party plugin isolation (the last phase of the original plan) is not started.
- Rust grew by about 21,500 lines, mostly MCP security, the connection manager, approvals and Skills over MCP;
  see `docs/principles-review-2026-12.md`.
