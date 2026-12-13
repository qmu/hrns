# Parent-owned artifact references

The child RAM result cache remains ephemeral. The Full Rust parent now reads
persistent UTF-8 artifacts selected in operator configuration and serves pages to
delegated children. The earlier Python reader is retained only as an evaluation
helper at `eval/legacy_artifact_reader.py`. The Rust stdio binding and public Lua extension are connected. No new
field is added to task protocol v1: the parent can describe selected references
in `memory`, while its separate reader allowlist remains the actual authority.

Enable the parent service explicitly in operator configuration:

```json
{"parent_artifacts":{"directory":"/private/owned/artifacts","ids":["<64 lowercase SHA-256>"],"max_pages":32,"max_bytes":65536}}
```

The grant is parent-only and is omitted from child config. It requires a Full
parent and a delegated task; the Rust parent sets the child's `artifact_stdio`
transport automatically. Explicit child `artifact_stdio` still requires `--task`.
Standard loads `parent_artifacts` through the same public
Lua tool API as other extensions; the tool is absent while the transport is off.
Use `--extensions none` to omit Standard behavior, or explicitly select
`--extensions parent_artifacts`. A Minimum build can load the identical source
with `--plugin /trusted/hrns/lua/parent_artifacts.lua`. No execution permission
is required. A missing/denying parent service produces a tool error; there is no
local-file or network fallback. The worker stores no parent artifact body beyond
the active page/tool context and existing bounded result machinery.

The parent prepares a private owned directory (mode 0700), outside the workspace.
Each artifact is an owned regular mode-0400 file named by the lowercase SHA-256
of its bytes, with one link and at most 8 MiB. The parent must prevent writers and
exclude the directory from child/tool mounts. This component does not publish,
import, write or garbage-collect files, or create an isolation boundary itself.

The Full parent opens this grant once per runtime and shares its allowance across
local, scoped and SSH children of the same supervisor. Neither the grant nor the
directory path is sent to a child. The old Python transport remains only in
historical evaluation controls.

The reader grants at most 16 IDs. It opens descriptors without following final
symlinks, rejects special/hardlinked/writable files, and verifies SHA-256 and UTF-8
from a bounded 8 MiB initial read before granting access. Descriptors stay pinned. Each
page checks size, identity and mutation timestamps before and after reading.
Trusted parent paths, kernel/filesystem metadata and immutable backing remain
assumptions; this is not a proof against privileged storage writers. Initial
verification reads the full selected artifacts, but does not retain them in RAM.

The optional parent transport accepts exactly:

```json
{"type":"artifact_request","request":{"id":"<64 lowercase hex characters>","offset":0,"limit":4096}}
```

It responds with `artifact_response` and a `response` object containing `id`,
`offset`, `next_offset`, `total_bytes`, UTF-8 `content`, and `eof`. Limit is 4–4096
bytes. Page ends preserve UTF-8; offsets inside a character are rejected. EOF
returns an empty page. Follow the returned offset for exact reconstruction.
Failures use the bounded `{"error":"artifact_unavailable"}` response without
parent paths or storage exceptions. Unselected IDs never become filesystem paths.

The parent caps requests at 32 pages and returned content at 64 KiB (both may be
lowered). Invalid UTF-8 offsets and changed-file attempts consume a page once
admitted; empty EOF pages also consume one. Byte reservation is conservative:
the requested available extent must fit the remaining byte allowance even if a
UTF-8 boundary would shorten the returned page. The existing frame, output,
sequential-response and terminal-result constraints still apply. Artifact RPC is
disabled unless the parent has an explicit grant, and counts
separately from inference/execution. Reusing the reader across fresh workers
prevents a restart from resetting artifact allowances.

Validation covers bounded Unicode reconstruction, quotas, malformed requests,
unauthorized IDs, corruption, symlinks/hardlinks/FIFOs, writable files, and two
fresh synthetic protocol clients sharing one allowance. These clients verify
parent mechanics; they do not demonstrate container isolation. Actual Rust-worker integration additionally runs two fresh
children under Standard and Minimum presets, then repeats with a true Minimum
build loading the identical Lua source. The first reads a granted artifact; its
actual handoff becomes the second child's memory. The second receives a refusal
because the same parent reader's one-page allowance is exhausted. Trusted test
hooks verify observed content/refusal. No provider/executor call, workspace write,
effect or child session file occurs. Responses are fixtures, not live quality.

The Lua tool reserves metadata space within `tool_output_bytes` and lowers its
page cap accordingly. Rust independently checks ID syntax, offset/limit bounds,
response identity, UTF-8 byte length, progress, total size and EOF consistency.
It does not independently verify the full artifact digest from a page: parent
storage verification is part of the parent trust boundary. Model request budgets
still belong to the existing parent broker and are separate from read allowances.
Reconstructing a reader after a parent restart requires the application to restore
its remaining allowances; this reader does not persist a quota ledger.


Consumer-level negative controls additionally run eight invalid parent page bodies
(wrong ID/offset/EOF/progress/size, extra fields, unknown error and null), plus
five invalid tool requests and a disabled-service case. Actual Standard and
Minimum workers turn invalid pages into tool errors without putting the synthetic
page-content marker into tool results. Invalid requests and disabled service do
not reach the parent callback. Neither inference nor execution is called as a
fallback. Two separate setup controls verify that both builds reject
`artifact_stdio` without `--task`, before emitting any RPC. These are native,
fixture-driven protocol checks, not model-honesty or container-isolation evidence.


A subsequent positive continuation control reads a 153-byte UTF-8 artifact across
three fresh children: 63, 63 and 27 payload bytes. Each child's actual handoff
becomes the next task's memory/cursor; parent metadata validates that cursor.
Trusted hooks check observed pages and memory, and the parent reconstructs exactly
all source bytes. Outcomes are partial, partial, completed; the shared three-page /
153-byte allowance ends at zero. No workspace/session state or effects are used.
Native checks cover Standard and true Minimum builds using the same Lua source;
Pi checks cover both presets on the frozen Standard ARM64 worker `9b9cc5...`.
These fixture-selected tool calls/outcomes verify mechanics, not model-generated
handoff quality. Evidence: `eval/evidence/positive-artifact-continuation-interpretation-1.json`.
