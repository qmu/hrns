# Proposed stable optional tool interface

Status: shared execution-boundary prototype implemented; the complete presentation
profile is experimental; native/deployment qualification and real inference remain open.
Not registered for inference or approved for default promotion. The nine-axis goal is
unchanged. User requirements and product-requirements.md take precedence.

## Evidence and target

The accepted graph observation uses50,559 tokens versus accepted Pi40,264 and
Claude Code34,412. That single exposed task identifies an efficiency weakness,
not its cause. The new [input layout controls](../eval/evidence/input-layout-20261115/README.md)
measure a supplied-reference first HTTP body: tools25,197 bytes, system7,129,
messages3,477, framing/options157; total35,960. Bytes are not tokens. Neither this
fixture nor the364-byte optional memory-guidance change establishes task savings.

The next hypothesis is a stable, parent-selected model interface that leaves
permitted implementations and detailed schemas available on demand. Merely
removing capabilities or changing a signed tool declaration after discovery would
not satisfy it. Keep current defaults and the existing concise recipe separate.

## Proposed implementation boundary

Start with an opt-in Standard/Full coding policy, using host.coding_agent. Keep
frequent direct tools and formal completion available. A bounded schema lookup
may describe a permitted latent tool without executing it. At most one target
operation may execute per routed call; forbid recursive routing and routed
completion/lifecycle bookkeeping. Do not create a new agent or an extra model
call to discover tools. Python remains a test driver only.

A router must reuse normal argument validation, before-tool policy hooks, native
host definition checks, filesystem/process/resource boundaries and accounting.
Parent selection must be immutable for the session and must respect current flow
restrictions; it cannot infer grants from a model-supplied tool name. Unknown or
unsupported targets fail without effects. Existing deployment enrollment must
still bind exact target metadata; this needs source audit before implementation.

Keep the vendor conversation's original tool name, call ID, arguments and native
blocks unchanged. Record the canonical executed action and routing identity in
trusted observations, without fabricating another model call. Source-edit/check
receipts, failed-edit/dependent-exec suppression, output artifacts, native-final
restrictions and bookkeeping-only completion batches must behave exactly as with
direct calls. Treat these as integration requirements, not incidental UI labels.
Keep ordinary Full TUI rendering and restart evidence usable. If this cannot be
implemented with the current public Lua API while preserving those invariants,
add a small shared core mechanism rather than simulating trusted events in a
recipe or bypassing checks through direct host calls.

## Qualification before real inference

1. Compare exact available target sets and parameter validation, including
   read-only/flow/child restrictions and unknown targets. No permission expansion.
2. Pair normal direct/routed read, guarded write, failed edit followed by exec,
   source-bound final checks, clipped output/result paging and formal completion.
3. Qualify native signed tool-use/result history, unchanged model-facing catalog
   across discovery/execution, original-source compaction/restart and exact target
   enrollment. Preserve every failure and unsupported path.
4. Exercise actual CLI and ordinary Full TUI, interruption/unknown effects,
   declaration changes, malformed arguments and no automatic replay. Observe
   provider bodies/layouts and known usage independently.
5. Run required Cargo configurations sequentially, build Full, then native tests.
   Do not claim time/token savings from schema byte reduction or scripted output.

Only then preregister a finite quality-first comparison, with varied useful tasks,
unchanged model/context/resource and aggregate budgets, fixed condition order,
independent functional and operational graders, all costs/failures retained and
unknown-usage/cleanup stops. Define success and stop rules before calls; no reuse
or regrade of closed graph/memory trials. Compare equally accepted quality first.
Do not promote a default on one family or replace the open persistence, parallel,
safety, elasticity, extension, compatibility and lightweightness evaluations.

## Execution-boundary qualification checkpoint

The [HTTP/TUI restart and memory controls](../eval/evidence/tool-routing-http-controls-20261115/README.md)
now cover a constant three-tool presentation for a selected three-target fixture,
original proxy/result pairing across fresh Full restart, routed source retention,
original artifact recovery and post-write stale-excerpt invalidation. These are
supplied-reference controls with zero external model calls. They do not implement
or qualify the complete Full presentation profile, signed native vendor history,
routed deployment, interruption or real task efficiency. Those gates above remain
open before inference registration or default promotion.

## Optional complete-registry presentation prototype

`recipes/coding_stable_tools.lua` now keeps frequent tools, parallel subagents
(which may use the direct completion callback) and all bookkeeping tools direct.
It selects every other registered tool for immutable routing, adapts discovery to
return names without enabling schemas, and preserves the entire catalog/registry
for enrollment. It must load last and refuses toolset variants, late registration,
metadata changes and implementation replacement. It changes no default.

The actual Full TUI inventory includes queue tools absent from headless list-tools.
Qualification must compare against that same runtime's registry, not substitute a
headless inventory. Under unchanged permissions, scripted HTTP requests are stable
through discovery, execution and fresh TUI resume. A flow refusing either helper
keeps its permitted direct catalog; this preserves capabilities without granting
helpers but does not guarantee stable declarations across flow transitions.
Children retain direct catalogs. Native signed-history and deployed execution
still need independent qualification; name reachability is not behavioral proof
for every capability, nor evidence of task efficiency.

## Native projection and local enrollment checkpoint

[Native Responses and indexed Runtime controls](../eval/evidence/stable-native-responses-controls-20261115/README.md)
now preserve exact synthetic opaque/native function-call items through six Standard
and Full native requests with a constant catalog. Fixed local deployment adoption
admits helpers plus latent targets and rejects an omitted target before inference.
These observations do not qualify real vendor signatures, a new Linux worker,
remote deployment, interrupted effects or real-model efficiency. No default or
inference registration is implied.

## Current Linux checkpoint

[Current offline Linux build and controls](../eval/evidence/stable-routing-linux-build-20261115/README.md)
produce candidate4023da72944c5ad09eec02b2f78df547460781cf29e7c8efe8f1510b163f134b
and qualify the five actual CLI routing controls plus three existing native context
controls. The preceding candidate lacks routing and remains bound to old trials.
This is not Linux TUI, remote deployment, interruption or real-model qualification.

## Interrupted routed execution checkpoint

[Actual macOS Full interruption controls](../eval/evidence/routing-interrupt-controls-20261115/README.md)
cover TUI Esc/continue and hard process loss/fresh resume of a selected routed exec.
Both preserve the original proxy call, unknown result and one observed effect
without automatic replay. Exec is normally direct in the complete presentation
profile; arbitrary latent workflows, Linux TUI and remote lost effects remain
outside this qualification. No inference campaign is registered by this checkpoint.
