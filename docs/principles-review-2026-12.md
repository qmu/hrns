# Principles review after the plugin rebuild (2026-12)

The plugin rebuild (branch `work/plugin-architecture`, change record
`.workaholic/changes/20261214-212000-plugin-architecture.md`) re-derived hrns from six basic forms: Plugin,
Contribution, Capability and Grant, Profile, Origin and Identity, and Approval. Minimum, Standard, Full and Web are
now built-in bundles of plugins (`--bundle minimum|standard|full|web`), and a custom JSON bundle can describe any
state in between. This note checks the original principles against measurements taken on one Apple-silicon Mac on
2026-12-15. It compares main (663040e) with the branch (be0c8af). Each build is a release build of one tier.

## Measurements

The **one-turn** columns are the median of 11 runs of `--preset X --fixture` with one scripted assistant reply. That
includes loading the Lua plugins and one model turn. The machine was not idle, and repeated runs of the same binary
varied by ±40 ms, so differences in turn time below that are noise.

| Tier | Binary main → branch | `--help` RSS | One-turn RSS main → branch | One-turn time main / branch |
| :-- | --: | --: | --: | --: |
| Minimum | 2.03 → 2.25 MB (+11%) | 2.6 MB | 5.0 → 5.0 MB | 132 / 119 ms |
| Standard | 2.61 → 2.89 MB (+11%) | 2.6 MB | 5.5–6.1 → 5.7–6.2 MB | 120–165 / 152–171 ms |
| default | 4.17 → 4.45 MB (+7%) | 2.7 MB | 5.8 → 6.0 MB | 137 / 139 ms |
| Full | 10.62 → 12.11 MB (+14%) | 3.4 MB | 7.8–8.3 → 8.6–9.1 MB (+10%) | 165–262 / 160–227 ms |

The first request is unchanged in every tier, because the 14 request-shape fixtures are byte-identical. With MCP
servers configured, the Full turn-1 tool bytes changed as follows:

| MCP servers | main | branch |
| :-- | --: | --: |
| 0 | 2,382 B | 1,809 B |
| 1 | 10,802 B | 3,135 B |
| 10 or 50 | 69,742 B | 3,135 B |

Rust code grew from about 77,300 to 98,900 lines. Lua stayed about the same (9,600 → 10,000 lines), split across
more plugins. The Rust growth breaks down as:

| Area | Lines (of which tests) |
| :-- | :-- |
| MCP client and connection manager | 9,000 (1,200) |
| Forms and resolver | 4,100 |
| Approvals | 2,700 (460) |
| Skills | 2,300 (640) |
| MCP security | 1,500 |

## Principles

**Lightness.** The idle and per-turn cost of Minimum and Standard did not move. Full pays about 0.8 MB RSS and
1.5 MB of binary for:

- the MCP connection manager, which caps slots at 64 configured and 16 active, puts each server in its own process
  group and limits each frame to 4 MiB;
- Skills over MCP.

A Full binary run with `--bundle minimum` loads only Minimum's 4 plugins (Full has 7). Its one-turn RSS falls only
from 9.3 to 8.9 MB, because the larger binary dominates. For the smallest footprint, build Minimum or Standard;
a bundle chooses behaviour, not binary size.

**Minimality.** The core request did not grow. MCP context is now bounded: above 10 tools or 3,072 B, the prefix is
frozen and the model reaches tools through `mcp_search` and `mcp_call`. Fifty servers cost the same turn-1 bytes as
one.

The Rust code did not stay minimal. Most of the growth is security mechanism that used to be missing:

- sanitizing and bounding MCP text;
- one dispatcher with origins;
- content-bound approvals with descriptor-relative traversal;
- verified skill files.

Two kinds of ad hoc code were removed or folded into the basic forms:

- `host.coding_agent`, `host.preset` and the worker flags became the policy table and SessionPlan;
- three disclosure paths became one Catalogue.

The next minimality step is third-party plugin isolation, so that more features can leave the core.

**Speed.** Startup (`--help`, 5 ms) and one scripted turn (120–230 ms, noise-dominated) are unchanged within
measurement error. The time for the first turn with many configured MCP servers was not measured in this review.

**Stability.** Every tier passes its full test suite with 0 failures, one configuration after another:

| Configuration | Tests |
| :-- | --: |
| Minimum | 244 |
| Standard only | 489 |
| default | 507 |
| Full | 1,532 |

The native Web, conversation, skills and bundle drivers also pass. The load order of every built-in bundle is
pinned by golden load records. The resolver reproduces it exactly, and the live loader now runs from the
resolver's plan rather than from a parallel code path.

Known gaps:

- One TUI test (`test_ctrl_o_opens_the_tool_history`) also fails on main.
- One rewind test failed once under heavy load.

**Parallelism.** Workers no longer rebuild their configuration from command-line flags. Each worker receives the
parent's SessionPlan over a confined channel, and authority is re-derived from the current parent. A worker can
therefore never exceed its parent, and a stored plan or nonce cannot be replayed. The bounds on MCP connection
slots and process groups keep many concurrent sessions from multiplying child processes without limit.

**Extensibility.** A plugin is now a declared unit with contributions and grants. A bundle is data, so a custom
bundle can add, remove or inherit plugins without new code.

Bundles cannot widen authority:

- parent and task constraints are re-applied after resolution;
- relaxing a task limit is rejected;
- MCP skills still need their own approval.

**Security, added as a principle.** Every MCP operation passes one Rust dispatcher. Data that crosses origins needs
an explicit user mention. Workspace MCP servers and MCP skills need content-bound approvals, and headless runs use
only approvals made beforehand.

## What to watch

- Full's binary keeps growing (+14% here). Feature-gate the MCP client by bundle need if Full must stay near
  10 MB.
- Measure the one-turn time on an idle machine, and on `rpi-zero2-01`, before claiming any speed change.
- Third-party plugin isolation is the open phase of the original plan.
