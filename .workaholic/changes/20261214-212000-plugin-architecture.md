---
title: Rebuild hrns on plugin basic forms; add Skills over MCP and MCP context economy
status: active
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

## Verification

## Follow-ups
