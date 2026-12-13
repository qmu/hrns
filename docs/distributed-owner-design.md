# Cross-host queue ownership design

Status: unfinished Full v1 work. A logical queue workspace ID is recorded and
checked; an optional node ID and monotonic local owner generation are recorded
on a parent recovery and claimed jobs. Queue writes from an older local
generation are rejected. The Full daemon now acquires a private local coordinator
lease while holding `daemon.lock`, renews it during work, checks it before local
queue dispatch and settlement, and releases it on orderly shutdown. The current
daemon still implements only same-host standby. No cross-host takeover is enabled.

## Parent enrollment document producer

Full provides `hrns --root WORKSPACE --preset PRESET --config CONFIG
--deployment-snapshot PLUGIN_ROOT --plugin PLUGIN ...`. It prints one compact
`native_deployment_snapshot_v1` object containing `capabilities` (v3), `actions`
and `plugins_manifest`. The native startup projection and execution policy are
the same Rust functions used by the Runtime consumer; tool definitions come from
the actual initialized registry, initial_tools from the actual public catalog,
and the action identity from the loaded parent broker. There is no handwritten
duplicate of the execution-policy schema. Each artifact is validated against the
consumer's JSON/size limits before output. The combined envelope also passes
the native structural decoder with a 3 MiB byte ceiling.

Add `--deployment-output /PRIVATE_PARENT/GENERATION` to publish the generated
materials directly. PRIVATE_PARENT must already exist, be canonical, owned by
the current user and inaccessible to group/others. GENERATION is a new 1–80
ASCII alphanumeric/hyphen/underscore name, outside the workspace and plugin
package. The parent descriptor is retained before initialization; an existing
entry of any type refuses before initializers run. A later competing entry is
also protected by an exclusive atomic directory rename (Linux/macOS; unsupported
platforms refuse instead of falling back to replacement). Linux uses the kernel
renameat2 syscall directly so static-musl builds do not depend on a libc wrapper.

The producer writes canonical capabilities.json, actions.json,
plugins-manifest.json and publication.json into a new private sibling stage,
with directory 0700 and files 0600. Files and the stage directory are synchronized,
then source/parent identity and cancellation are checked before exclusive rename.
The parent directory is synchronized before success. Stdout now returns the
publication receipt: private material paths and hashes usable by the existing
client declaration/profile, without copying the actual documents through a model.
No existing generation is overwritten. Ordinary pre-commit failure removes only
the owned stage; SIGKILL/power loss can leave an unpublished stage requiring
explicit cleanup. A post-rename sync/identity error reports unknown publication
outcome and leaves the generation; no automatic retry or destructive rollback
occurs. Read-only reconciliation is described below; power-loss and physical
crash-boundary acceptance remain open.

Before initializers, the producer exclusively creates a private sibling intent
`.hrns-publication-GENERATION.json`, locks that inode for the invocation, writes
its prepared record and synchronizes the record and parent. The name stays
reserved after success or failure. Before rename it synchronizes the intended
publication receipt into that same locked inode. An existing intent refuses a
new invocation even if the generation is absent. Never remove this record to
retry an uncertain operation; a new generation is a distinct operation whose
initializer effects require separate consideration.

`hrns deployment-status ABSOLUTE_PRIVATE_PARENT/GENERATION` is a Full-only,
read-only command that bypasses Runtime, Lua, model/broker startup and transport.
It returns `native_deployment_publication_status_v1`, with
`scope:material_publication` and one outcome:

| Outcome | Meaning |
|---|---|
| `in_progress` | The reserved operation still has an exclusive lock; absence is not a failure verdict. |
| `applied` | The unlocked intent's exact receipt and all four canonical private files agree with the intended digests and fixed paths. |
| `not_applied` | A valid unlocked reserved operation has no visible generation in the retained private parent. This is not permission to replay initializers. |
| `conflict` | The observed generation conflicts with the intended receipt or reserved prepared operation. |
| `unknown` | No trustworthy intent, torn/malformed/missing material, unsafe file, or unstable identity prevents reconciliation. |

Reads use retained directory descriptors, no-follow/nonblocking regular-file
opens, single-link ownership/privacy checks, byte/JSON bounds and canonical
serialization. Receipt paths are compared with fixed generation filenames;
status never follows arbitrary receipt paths or visits the plugin root.
Old generations without an intent remain usable by the existing consumer but
are `unknown` to this command. The command neither mutates state nor registers,
grants, cleans stages or retries. Applied means the intended local material
bytes were observed; it does not attest initializer rollback, source/build
completeness, account effects, authority enrollment or survival of a later
power loss. Same-user privileged tampering is outside these cooperative private
file and lock guarantees. A killed pre-commit initializer can leave its own
workspace writes and an unpublished stage even when publication is not_applied.

This is parent-only metadata and does not initialize a client, write an authority
registry, acquire a grant or enable remote takeover. Save each artifact as
canonical compact JSON (including canonical key order and no trailing newline)
in the existing private material-registration workflow. The printed bundle is a
transport envelope, not itself a material file. The runtime-source manifest, installed binary profile, authenticated node/client
registration and independent remote fencing/resource checks remain separate.
Select an explicit stable inference route for a runnable v3 profile; the automatic
interactive broker's ephemeral route is not a stable deployment declaration.

The plugin package must not overlap the workspace. Selected members are checked
for duplicates/valid paths, read through a retained directory descriptor before
any initializer, and rechecked after catalog collection. The emitted manifest
covers selected members only. Source changes or root replacement refuse output;
already authorized initializer effects are not rolled back. This mode runs normal
native startup and selected trusted initializers within their declared effect
bounds; it is not an effect-free scanner. Native inference, supervisor child
dispatch and candidate validation remain disabled through the initialization gate,
including catalog callbacks. Local authorized reads/writes remain available.

Fixture inference, task/TUI/Web/daemon execution, existing deployment/plugin code
bindings, Lua overrides and custom workflows cannot combine with this producer.
Its stricter execution gate does not appear in the declared native capabilities:
the output describes the same ordinary Runtime invocation after enrollment, whose
pre-initialization inference/dispatch gate also stays closed until verification.
No credential values are added to these declarations.

## Full parent publication observation

A parent-selected config may grant up to16 named generations:

```json
{"parent_deployments":{"reports":"/private/generations/reports-001"}}
```

Names use1–48 ASCII letters/digits/hyphen/underscore. Generation paths obey the
publication observer's canonical/private-parent and bounded-leaf rules and must
not overlap the job workspace. The parent directory descriptor is pinned before
initializers; replacing that parent later refuses observation instead of granting
access to a new directory at the same pathname. Absent/untracked generations are
allowed so a parent can observe a previously interrupted or pending publication.

With the bundled builder extension (included by Full), the parent gets
`deployment_status({deployment:"reports"})`. Ordinary TUI turns first use
`tool_discover({query:"deployment"})`; headless/queue parents already offer the
complete tool set. The reply names the alias and returns the current
`material_publication` outcome and `automatic_replay:false`. Private paths,
receipts and material contents are not returned. Files are rechecked on every
call, including after queue-parent restart; an old tool result is not a fresh
observation. Unknown aliases/unsafe or replaced parents refuse with a generic
path-free tool error. No grant means no status tool. Queue cancellation, changed
owner generation and lease loss refuse before observation and are checked again
before a result returns.

The private map is absent from Lua/model and delegated-child Config JSON.
Trusted foreground/broker-worker reload retains it; an explicit child task
cannot supply it. A configured grant contributes parent_deployments_sha256 to
the v3 immutable execution projection. The field stays absent for unconfigured
legacy v3 profiles. Alias schemas carry names only, never directory paths.

This exposes the existing local read-only reconciliation through ordinary Full
TUI and queued parent tool events; it does not register a client/authority,
reinitialize a counter, publish a generation, resume a pipeline or start a worker.
In particular, applied is not a running/authorized deployment and not_applied
does not prove initializer rollback or permit replay. General unknown jobs must
still stop. Private registration and typed deployment recovery remain separate
integration work, alongside independent remote generation/resource adoption.

## Explicit parent grant for local client setup

The preceding string grant remains read-only. An object grant additionally
permits bounded private local-client setup:

```json
{"parent_deployments":{"reports":{
  "generation":"/private/generations/reports-001",
  "client":{"root":"/private/clients/reports",
    "config":"/private/reports-client.json",
    "sha256":"EXACT_PRIVATE_CONFIG_FILE_SHA256"}
}}}
```

Replace the digest placeholder with the64 lowercase hex SHA-256 of the exact
private v3 client config bytes, prepared by the trusted parent. This pins the
configuration contents as part of the existing parent grant/execution hash,
including across parent restart. Root must already exist, be owned/private and
canonical, and be disjoint from the workspace and generation. Config is a
canonical private owned single-link file outside workspace/client root (16 KiB
maximum). Transport references and immutable source/plugin packages must stay
outside the mutable parent workspace. The config must use the selected
generation's exact capability/action/plugin declarations and digests, plus its
explicit runtime-source package. Local binary/material/root checks are the same
ones used by the existing v3 client; no manually weaker client version is accepted.

`initialize_deployment_client({deployment:"reports"})` first verifies the intended
publication, immutable config and actual installed/material bytes. It reserves a
private generation-scoped `.hrns-client-GENERATION.json` external attempt, locks
it and synchronizes its contents and parent before any client initialization.
The record binds config/client fingerprints and state-root identity; it contains
no credential values. Only a newly reserved attempt may initialize. A matching
already-ready client is observed without changing its counter. Every subsequent
call only observes, including when client state/readiness has disappeared. An
invalid/torn/replaced intent is not overwritten. Different local clients must use
separate generation attempts; another client cannot inherit a generation's record.
The first attempted setup can
therefore remain unknown after a fault, without an automatic repair/retry.
The existing standalone CLI initialization semantics are unchanged.

`deployment_client_status({deployment:"reports"})` never initializes or creates
an attempt. Replies contain only alias, `scope:local_client_readiness`, outcome
and `automatic_replay:false`: ready, transport_unknown, untracked, in_progress
or unknown. Untracked does not mean never initialized; preexisting CLI state may
exist. Ready is current local fingerprint/readiness, not authenticated authority
registration, a grant or running worker. Transport_unknown preserves an issued
request/counter; setup cannot reconcile or replay it. Private error paths,
config bodies and key values never reach these tool results.

Both tools use named grants; clients/credentials are loaded only inside Rust.
No SSH/RPC command is sent. Root/config/attempt/material identities and queue
owner/cancellation/lease are rechecked through setup and before return. Read-only
or no-exec invocations expose observation only and reject direct native
initialization too. The initialization gate also stays closed during deployment
snapshot/adoption catalog checks; plugins cannot use this setup route to bypass
that gate. Ordinary Full TUI discovers these tools; headless/queue parents have
them directly. The grant is absent from child/model Config JSON.

This is one local provisioning step, not authority registry editing, typed remote
deployment recovery, rotation or independent remote execution. The external
attempt protects subsequent client-state loss while that attempt survives. It
does not establish history before the first tracked attempt or survive loss of
all external anchors. Configure it only for deliberately selected initial client
setup; do not use an untracked empty directory as proof of unused credentials.
Privileged deletion/migration, source completeness/build attestation, remote
policy/generation checks, hard resource/currency bounds and physical faults
remain open. General unknown pipeline jobs are not promoted by local readiness.

## Explicit parent bootstrap of local authority storage

An enrollment entry may also pin an authority reference:

```json
{"parent_deployments":{"reports":{
  "generation":"/private/generations/reports-001",
  "client":{"root":"/private/clients/reports","config":"/private/reports-client.json",
    "sha256":"EXACT_PRIVATE_CLIENT_CONFIG_SHA256"},
  "authority":{"root":"/private/authority","registry":"/private/registry.json",
    "sha256":"EXACT_PRIVATE_REGISTRY_SHA256"}
}}}
```

Replace digest placeholders with64 lowercase hex SHA-256 values of the exact
private files. The registry must already be prepared by the trusted parent;
these operations do not edit it or add nodes. Its v3 schema/key/profile validation
is shared with authenticated coordinator RPC, including strict field/version,
unique32-byte keys, bounded memberships and matching finite workspace policies.
The selected client's service, key, workspace grant and exact profile must match.
Other nodes' registered profiles remain declarations, not remote file attestation.

Authority root must already exist, be private/owned/canonical, and be disjoint
from the workspace, client state/config, generation and immutable code packages.
The canonical private registry is outside those locations and authority state;
its bytes, parent directory and root identities are pinned before initializers.
Registered key references are kept outside mutable/protected deployment data.
The reference and expected digest join the existing parent execution-policy hash.
Neither private paths nor keys are exported to model/child configuration.

`initialize_deployment_authority({deployment:"reports"})` requires an already
tracked ready local client and uses the existing external-seal bootstrap protocol.
It initializes only local registry readiness, replay counters and empty authority
queues. Every write phase rechecks the parent owner/cancellation/config/root
bounds. After readiness, existing counters/queues are never reset. An interrupted
pre-ready bootstrap can finish only while all retained counters/queues remain
unused; an external ready seal forbids recreating lost initialized state. This
is controlled bootstrap recovery, not replay of an authenticated request.

`deployment_authority_status({deployment:"reports"})` is read-only. It takes the
existing seal lock and validates the seal, exact readiness declaration, every
registered counter and each workspace queue/profile binding. Missing counters
or queues are not repaired. Replies have local_authority_readiness scope with
ready, untracked, in_progress or unknown; private failures use a generic error.
Untracked is not proof that a service never existed. Init is hidden/refused in
read-only/no-exec invocations and blocked during snapshot/adoption verification,
including catalog callbacks. Ordinary TUI tool discovery and queued/headless
parent calls use the same native service. No tool sends SSH/RPC or acquires a
lease; subsequent authenticated use remains a separate request/counter.

Ready here means checked local registry storage. It does not prove unique global
authority, SSH forced-command routing, client/server counter alignment, provider
billing, remote adoption or active workers. The external seal must survive for
the state-loss guarantee; history before bootstrap/all-anchor loss and rotation
remain separate. No registry migration, automatic authority replacement or
cross-host takeover is enabled. Private registry generation/editing, typed
deployment recovery, independent node adoption and physical two-host/resource/
real-account acceptance remain required.

## Checked local enrollment binding

Full `hrns deployment-binding /PRIVATE/binding-spec.json` prepares the exact
`local_binding` used by a v3 private client and its registry profile. The private
specification (16 KiB maximum, regular owned single-link file, no group/other
permissions) has exactly these fields:

```
{version:1, workspace_id:"queue-id", workspace:"/canonical/job-root",
 state_root:"/canonical/client-root", request_limit:100, token_limit:1000,
 materials:{
   runtime_source_sha256:{root:"/canonical/source",manifest:"/private/source-manifest.json"},
   plugins_sha256:{root:"/canonical/plugins",manifest:"/private/generation/plugins-manifest.json"},
   capabilities_sha256:{path:"/private/generation/capabilities.json"},
   actions_sha256:{path:"/private/generation/actions.json"}}}
```

Workspace and state root must already exist and be canonical/disjoint; the spec
and installed hrns executable must be outside both. Use the material declarations
from the publication receipt, plus an explicitly selected runtime-source package
manifest. The command uses the existing strict material consumer to hash/check
canonical documents, source/plugin manifests and every indexed member; hashes
are derived from actual bytes rather than copied into a handwritten profile.
The installed executable uses the same bounded single-link/owner/mode/streamed
hash checks as client preflight, with inode/name replacement checks and a final
rehash. Workspace/state descriptor identities and materials are checked again.
Finite request/token ceilings use the existing registered-profile validator.

The compact `native_deployment_binding_v1` result contains
`{kind,version,local_binding:{workspace_id,profile,materials}}`. Put the exact
local_binding into the private v3 client and its profile into the selected
registry workspace binding. Transport credentials remain in the trusted parent
and are neither read nor included by this preparation command. It does not
execute plugins, initialize/reset a client, mutate the registry or send a request.
An existing initialized client and authority still reject incompatible policy
changes; producing new metadata cannot rotate their readiness or counters.

This is enrollment preparation, not enrollment authorization or complete parent
provisioning. Source-manifest completeness, reproducible source-to-binary binding,
actual v3 Runtime policy adoption and remote generation/resource checks remain
separate. The existing Runtime revalidates files/configuration before use. The
command does not attest an in-memory image, active remote worker or provider
billing, and does not enable cross-host dispatch. TUI/queue integration must
still own private registration, deployment status and recovery as one workflow.

## Current Runtime material consumer

Full parent configuration may select an already initialized private v3 client:
`"deployment_client":{"root":"/parent/client-state","config":"/parent/client.json"}`.
Both paths must be canonical and absolute. Runtime requires the matching job
workspace, installed executable/file profile, readiness fingerprint and an idle
or returned client state. Missing readiness, an issued/unknown transport, older
client versions or changed indexed materials refuse before Lua initialization.
This reads local deployment policy; it does not send SSH, spend a counter,
obtain a grant or authorize remote takeover. The private reference is omitted
from Lua/model/delegated-child configuration and retained only for trusted
parent-worker reload. Explicit references join the parent policy identity.

The consumer reads every selected plugin through the retained package descriptor
and manifest byte/hash receipt, in argument order, before any plugin runs.
Unindexed/duplicate selections refuse, and each selected source keeps Runtime's
256 KiB limit. Retained UTF-8 strings are executed directly. Package/workspace
identities and all declared materials are checked again before constructor
success. Changes during initialization reject success without rolling back
effects already made. Transport credentials are dropped before entering Lua.
Other plugin receipt policies, Lua-directory overrides and live-plugin overrides
cannot be combined with this mode. An operator workflow is currently allowed
only if it exactly matches the bundled initial workflow, including the daemon's
automatically prepared default; custom workflow adoption still needs binding.

Source manifest verification is not source completeness or reproducible-build
attestation. Capability/action documents are hash verified and compared with
actual startup policy as described below. Delegated and remote
executors still need their own adoption and generation gates. This consumer
must not be mistaken for completion of the physical dispatch adapter or
permission to fall back to v1/v2.

The Runtime capability document now has the exact shape
`{version:1,native:{...},plugins:[relative_members_in_order],tools:[...]}`.
`native` must equal the actual preset, selected bundled extensions, read_only,
allow_exec, executor_stdio/socket, broker_stdio/socket, parent_stdio,
artifact_stdio, Docker policy, named SSH policy, candidate validator path,
tool-server mode and tool image. The ordered selected plugin members must also
match. These checks run before storage/Lua initialization. The tools list must
equal Runtime's actual post-initialization `hrns.catalog()` output before the
constructor succeeds; this validates startup schemas, not only plugin filenames.
Unknown/missing fields and old arbitrary capability declarations do not pass
this Runtime consumer. Client-only material checks remain byte verification.

The action document must equal
`{version:1,policy_sha256:<canonical broker policy fingerprint>,catalog:<Broker.catalog()>}`.
Without a configured parent broker the fingerprint is null and the catalog is
`{actions:[]}`. The loaded broker's existing fingerprint covers canonical private
configuration, including details absent from the public catalog; it does not
hash secret values. The comparison occurs before any plugin initializer, and
neither comparison sends a request. Initializers cannot use native complete,
decide, supervisor child dispatch or candidate validation until catalog checking,
material revalidation and final queue fence checking finish. Plain local writes
by authorized initializers remain possible and are not rolled back on rejection.

These document hashes already belong to the registered profile, so changing a
selected plugin order/subset, bound native field or startup catalog requires a
new matching private enrollment/profile. The continuous contracts below cover
later registry/catalog/request changes; independent remote adoption is still
required before enabling remote dispatch. The v1/v2 projection does not bind
numeric/provider/model policy. No version claims hard currency/topology enforcement,
target executable or loaded-image attestation, custom workflow support, or
independent delegated/remote policy adoption.

Continuous tool contracts now distinguish schemas from a temporary menu.
Capability document v1 keeps the preceding shape and treats its startup tools
as the allowed definitions. Version2 adds `initial_tools`: `tools` must equal
the complete registered `hrns.tools` definitions at startup, while initial_tools
must be an admitted subset and equal the initial public catalog. Both definitions
and initial menu are pinned by the capability document hash; this does not
reinterpret an old document or silently enlarge its allowed tool set.

Version3 adds the required `execution` field while retaining version2's registry
and initial menu semantics. Its value without a parent deployment-observation grant is:

```
{config: Config.to_json(),
 inference: {model, base_url, max_tokens_parameter, model_options, elastic},
 daemon: {max_requests: daemon_max_requests, max_tokens: daemon_max_tokens},
 parent_artifacts_sha256: null | SHA256(canonical parent_artifacts JSON)}
```

Here `config` includes per-worker context/file/tool-output/Lua memory and
instruction limits, request/token/turn/subagent/tool-call limits, timeout/retry
policy and the effective resource/feature flags. `inference.elastic` is the raw
parent grant, in addition to the effective public ceilings in config. Existing
native fields bind broker/executor endpoints and transport switches. This is
an exact immutable startup-policy match, including reductions as well as
increases; any intentional change requires new matching enrollment. The artifact
grant digest binds the parent-only input without putting its contents in this
document. Credentials/secret values remain outside this projection.

The comparison occurs before workspace storage or Lua initialization. Version3
rejects local fixtures, even with list-tools, because the production document
does not bind fixture responses and catalog callbacks could start a model call.
`--list-tools` without a fixture remains available for offline enrollment.
Missing/malformed v3 execution never falls back to an older schema. Existing
v1/v2 documents keep their earlier limited contract and are insufficient for
future physical dispatch; that future adapter must require v3 or stronger and
its independent generation/resource gates. Pinning configuration does not turn
Lua policy thresholds into OS hard limits, validate provider usage or pricing,
or attest the selected provider's actual model. A complete parent enrollment/
remote dispatch workflow and physical acceptance remain open.

Each native complete/decide and post-startup Runtime.tools publication checks the
current public catalog against immutable Rust definitions. Version2/3 also check
the current registry before and after catalog callbacks by reading its actual
tables rather than trusting a replaced Lua schemas helper. Registered/menu/request definitions may be removed or
reordered; new names, changed definitions, duplicates or more than1024 rows
refuse. Complete additionally validates the owned JSON request's tool list and
forced function choice before Provider spends a call. A forced function must be
both admitted and advertised. Catalog callbacks cannot recursively start model
requests during verification; a guarded reset restores the check after errors.
The queue claim is checked again after callback evaluation and before inference.

Provider also refuses raw request model/stream/output/effort controls, completion
multiplicity and legacy functions/function_call on every route, before charging
a request. Model/output/effort changes use the native validated options ceiling.
Config model_options cannot overwrite the checked tools/tool_choice, inject
legacy tools, multiply completions or add an alternate output limit. This closes
the direct HTTP merge gap after deployed tool validation. It does not yet bind
the chosen provider/model/effort/numeric ceilings into the deployment capability
document or establish a price/currency guarantee.

The separate decision route rejects chat tool/choice/legacy fields, stream,
completion multiplicity, output/effort overrides and options before charging its
independent call allowance. Granted decision model-to-endpoint mapping remains
native. This prevents that route from bypassing the ordinary request exclusions;
it does not establish a provider-independent hard price/output guarantee.

Bundled core dispatch calls host.check_tool after before_tool hooks and before
the selected run function. This validates the actual selected schema, and the
v2 registry, without executing another catalog callback in the dispatch gap.
Thus a definition changed by a dispatch hook cannot run merely because the
earlier request was valid. Current tools metadata is checked for native external
tool-server callers too. These are schema/interface contracts for trusted
parent-selected code. They do not attest function bodies or isolate hostile Lua
that directly invokes permitted native host effects or replaces the dispatcher;
native authority checks and code provenance remain separate requirements.
The1024-row check alone was not a memory guarantee. Lua→JSON boundaries now
use lua_json::Budget: depth64,65,536 traversal/entry nodes and an encoded-byte
ceiling are charged before Rust data allocation or alias expansion. Shared
subtrees are charged on each output occurrence, and cycles, non-finite or
executable values and non-array metatables refuse. Strings are length checked
before UTF-8 scanning/copying, with exact JSON escape accounting. Dense implicit
arrays and tagged empty arrays preserve their JSON shape.

Generic Runtime JSON inputs, model requests, JSON encoding and workflow/trial/
fleet/daemon policy encoders use this conversion. General data is capped at
8 MiB; Runtime encode uses twice max(file_bytes,context_bytes+64 KiB), capped at
8 MiB. Model snapshots use context_bytes+64 KiB+8 KiB for options before
Provider's existing post-options envelope check. Catalog/selected schema uses
1 MiB, and all registry rows share one budget rather than multiplying it per
tool. Typed command/inspection argv checks128 entries and32 KiB raw string bytes
before copying; queued inputs check64 entries/32 KiB. Extension trial fixtures
are preflighted before typed string copies.

JSON text now has an allocation-free structural preflight before tree parsing:
input byte ceiling, depth64 and65,536 traversal/entry nodes. A fixed65-byte
container stack tracks structure; quoted/escaped content is not counted as
containers. Array entries and object keys/values are charged, including duplicate
keys even if the generic parser will later replace a value. Existing parsers
still validate grammar, numbers/UTF-8 and protocol-specific duplicate/collection
rules. This preflight is not an alternate JSON grammar or a relaxation of those
rules, and it introduces no new Minimum dependency.

Runtime/trial Lua decoders borrow Lua string bytes rather than first copying
them to Rust String. Runtime uses its encode byte ceiling, trial caps8 MiB;
workflow/harness validators retain their strict control byte limits. Control JSON
parsing, direct HTTP/Responses/stdio model replies, executor replies, task/config/
fixture input, lease/state loads and the non-OAuth control-store fallback also
run preflight. Generic native parsing caps8 MiB while tighter existing response,
frame and file limits stay in place. Storage snapshot/log/control-store writers
preflight before publication so the new read shape limit cannot replace readable
state with a snapshot it would reject. Local daemon queues validate the complete
encoded record with their strict reader before replacement and before publishing
archive receipts; the authority queue already applies that wrapper check.

TUI report/recovery hints, saved session history/search/tool details, run-state/
usage/watch recovery, nested tool receipts and live worker stdout use the same
preflight. Existing optional display readers skip invalid events; strict watch/
state readers refuse rather than trusting them. Web event paging counts a refused
tree as malformed and still advances its offset to later valid events. Delegated
worker frames preflight before protocol dispatch. Existing byte/line/page limits
remain unchanged. These checks do not retroactively validate already-built Value
trees or cap the aggregate allocation across a page/session/topology.

These are per-conversion/output construction bounds, not measured process RSS
or a hard whole-topology memory limit. Remaining direct typed/native or library
allocations and other JSON readers, global cgroup/OS limits, numeric/
currency/topology gates and two-host resource faults remain part of P7 before
physical remote dispatch is enabled.

## Why the current lock cannot be extended by configuration

`src/daemon.rs` holds a kernel file lock for the lifetime of the owner, binds
the queue to one canonical workspace path, and records a per-job random epoch.
The lock has no portable cross-host failure signal. A dropped network mount may
let another host believe the lock is free while the old owner still has an
in-flight Docker, SSH, browser, S3, or Drive effect. A local path and PID also
do not identify the same workspace or process on another machine. Changing the
path check or adding a heartbeat alone would allow duplicate effects.

## Required protocol

1. Keep one durable coordinator for a queue. It grants a monotonically
   increasing owner generation with an atomic compare-and-swap. Each grant has
   a lease deadline and an authenticated node identity. The queue and all
   claims record the generation. A contender may start only after it has a new
   grant, not merely after it misses a heartbeat.
2. The owner renews before its lease deadline and stops dispatching effects
   when renewal fails. Every native queue mutation and new child dispatch checks
   the current generation. A stale owner may still finish an already dispatched
   external effect, so a new owner must treat its recorded `running` job as
   unknown and must not replay it automatically.

   The Full runtime currently has two dispatch styles that the fence must
   cover. `lua/core.lua` calls `host.check()` around ordinary conversation
   tools, but generated `lua/pipeline.lua` and `lua/builder.lua` call native
   `host.exec`, `host.write` and `host.inspect_artifacts` directly. Delegation,
   queue submission and credentialed `hrns-broker` operations are additional
   native effect entrances. A Lua-loop-only check cannot establish this gate:
   attach the coordinator grant to the queued Runtime and check it in the Rust
   host functions immediately before their effects. The grant must also be
   checked by native child dispatch and queue record writes. Treat any failure
   after an external request is sent as unknown until reconciled.

   The queued Full Runtime carries both its queue claim and local coordinator
   grant. Native `host.write`, `host.exec`, `host.delegate`,
   `host.inspect_artifacts`, `host.check`, `host.save`, `host.event`,
   `host.complete`, `host.decide`, candidate validation and queue report/intent
   writes check the grant before beginning; model calls also check it after
   returning. A generation-change test rejects the old claim. A queued Runtime
   fixture shows that releasing a grant while the queue claim remains live
   refuses later write, exec, save, event and model calls. These checks do not
   provide an atomic fence across an external effect or cover every native
   effect entrance. A shared renewal-failure flag also rejects new effects
   immediately, before the previously recorded lease deadline.
   The daemon seeds this claim/grant in `Runtime::new_queued` before workspace
   state or Lua initialization. Pipeline/harness record callbacks are installed
   before core/extensions/plugins run; initialization cannot use an unbound
   effect host and acquire its claim only afterwards. Checks at entry, after
   plugin receipt reads, before Lua, and before constructor success reject stale
   initialization. A no-watcher control releases a real local grant during a
   plugin initializer while leaving its queue claim live: later write and exec
   are refused. The same unbound Runtime permits both effects as a differential
   control. Existing effects are not rolled back, and check-to-effect races,
   delegated grant propagation and remote executor adoption remain open.
   The complete four-condition initializer differential also passes on the
   physical aarch64 Pi with hash-verified same-source ordinary/libtest binaries.
   The restricted offline builder cannot run its unbound native exec control
   because rootless namespace creation is denied; those failed units are kept.
   The Pi result supplies that positive control without weakening the builder
   or changing Pi services. It still tests one local coordinator and does not
   prove independent hosts agree on ownership.
   The direct queued-parent browser path now rechecks its grant before each
   saved DOM step and before each parent HTTPS fetch or download within one
   `browser_run` call. A delegated child's browser path still uses inherited
   cancellation state without its own coordinator grant. An actual browser
   login/PDF regression passes. A separate daemon/browser control holds the
   first HTTPS response, stops the daemon until its observed grant expires,
   resumes it, and confirms no later form POST, unknown job outcome and Docker
   cleanup. The concurrent cancellation watcher also participates in that
   control, so it does not isolate the new synchronous check's contribution.
   The parent native `hrns-broker` also rechecks the grant immediately before
   each HTTPS send, including OAuth refresh, a transient GET retry and
   authentication recovery. The queued browser passes that check through its
   broker fetch/download requests. A stopped-daemon fault control expired the
   lease during the first 503 response and verified that the broker sent no
   second GET; the queue job stayed unknown. A failed pre-send check records
   `not_sent`. The gap between the check and the send remains, and an already
   sent effect may still be unknown. Delegated children use inherited
   cancellation without their own grant.
   The direct queued-parent native Docker path now checks the grant before
   container creation, start, workspace import, requested command, export and
   workspace commit. Cleanup remains possible after grant loss. An actual
   Docker control revokes the grant after creation and verifies no requested
   command ran and the container journal ended removed. Delegated children and
   executor-server requests have inherited cancellation but no separate grant;
   an already started command is still an uncertain effect after owner loss.
   The ordinary queued-parent `host.exec` now checks its grant again after a
   command returns, before recording a successful tool receipt. A local
   generation-change control lets a command start and finish after revocation
   and confirms the result is rejected. This only prevents a stale success
   report; it does not undo an already started command or independently fence
   the executor service.
   The same post-return claim check now covers native `host.write`,
   `host.create_new`, `host.delegate`, `host.inspect_artifacts`,
   `host.check_candidate`, `host.save` and `host.event`. A lost claim rejects
   their success return after an effect and leaves a child effect receipt
   unknown where applicable. The added checks are not atomic with an external
   effect; the existing owner-loss tests cover pre-dispatch and in-flight exec,
   not each new return boundary separately.
   The direct queued-parent browser also passes its grant through Docker
   container creation and start before its existing DOM-step checks begin. An
   actual Docker control rejects ownership after creation and verifies the
   browser handler never runs and cleanup completes. The real Chromium
   certificate-login/form/PDF regression still passes.
   The direct queued-parent SSH deployment now uses the queued Runtime's
   cancellation flag for bootstrap, allocation, copy, remote-file transfer and
   tracking. It checks before each transport spawn and before remote-run, and
   rechecks before each local output publication. Cleanup remains available
   after cancellation. Local transport controls cover cancellation before a
   step and during a running step; the four native SSH deployment controls pass.
   This narrows the stale-owner window but does not authenticate or fence the
   remote host, close a check-to-send race, or resolve an already sent effect.
   The isolated executor's stdio path also checks the queued job cancellation
   flag before request transmission and during response waits. Abandoning a
   sent request is still an unknown external effect; the parent service may
   already be executing it.
3. Each workspace has a stable logical identity independent of host paths.
   Local paths are node-specific bindings to that identity. A node may claim a
   job only after it verifies the required input hashes, policy identity,
   executable, plugins, credentials and target capabilities on that node.
   Absence or mismatch leaves the job queued or blocked with a visible reason.
4. Use a per-job execution generation in all native child requests, reports,
   artifacts and queue intents. Reject late writes from an older generation.
   Remote destinations that cannot enforce this token require read-after-fault
   reconciliation or an idempotency key. A local record alone is never proof
   that a cloud effect did or did not occur.
5. After takeover, recover owned local Docker/SSH resources for the new node
   and reconcile the old node's outstanding effects separately. Preserve the
   old node's receipts and unknown outcomes. Only an independently verified
   pending suffix may continue; never rerun a completed or uncertain prefix.
6. Expose active node, generation, lease observation, stale-owner rejection,
   recovery state and per-job reason in TUI, Web and queue status. A standby
   continues serving reads but cannot mutate the queue outside the coordinator
   protocol.

## Implementation order and gates

### Cross-host boundary to implement next

The current local `Coordinator` and `Queue` both open paths on the executing
machine. Reusing their file locks on a shared mount is not a coordinator. The
first remote implementation must introduce one authoritative service and make
the daemon use its grant for every owner decision. Keep local mode unchanged
until the following gates pass:

1. Give each node a pinned identity and a private client credential. The
   coordinator authenticates that identity on every acquire, renew, release
   and current-grant check; it does not accept a caller-supplied `node_id` as
   proof. Bound request size and time, reject replayed or out-of-order owner
   mutations, and keep grant tokens out of status and model-visible records.
   The service alone reads and atomically updates durable generation/lease
   state. A disconnected client must fail closed before new effects.
2. Store a node-specific canonical workspace binding under the stable logical
   workspace ID. A node claiming a queued job must prove the required input
   hashes, policy identity, binary/plugin versions, credential action catalog
   and executor capabilities against its own binding. The existing single
   `root` field remains the local-mode binding; do not reinterpret that path
   on another machine. Reject an unknown node binding before acquiring a
   queue claim or starting a child.
3. Attach the authenticated remote grant to the queued Runtime and native
   broker/executor boundaries. The existing `LeaseFence` checks must consult
   the service. Queue publication itself must be an authority-owned transaction
   with the grant check and revision update under one lock; a separate remote
   check plus a local save is insufficient. A remote grant cannot make an already sent HTTPS, SSH or Docker effect atomic;
   owner loss leaves that effect and its job unknown until independent
   read-back. A new owner never replays a running prefix from a prior
   generation.
4. Only after isolated auth, replay, network loss and local path-binding
   controls pass, run two physical nodes against the same logical queue.
   Kill and partition the first owner during an effect; prove one claim, no
   newly dispatched stale-owner effect, retained unknown outcome, and a
   verified pending-suffix continuation. Measure both parents and children.

### Initial authenticated service boundary (development)

Full now has a parent-only `coordinator-rpc AUTHORITY_ROOT PRIVATE_REGISTRY`
stdio entrypoint. This is the service boundary for an explicitly configured,
host-key-pinned SSH forced command. No TCP listener or remote daemon takeover
is enabled. The existing local `Coordinator`/`LeaseFence` mode is unchanged.
The parent-private SSH client adapter is now implemented separately; provisioning,
credential rotation, authenticated workspace bindings and executor fencing remain
required before two-host acceptance. Daemon owner decisions still use local mode.

The private registry has version2, a fixed `service_id` and up to16 `nodes`. Each node entry has an
absolute `key_file` and 1–16 allowed logical `workspaces`. Key files contain exactly
32 random bytes and use the existing parent private-file guard (owned, one link,
private mode, outside the authority root). Different nodes must have different
keys. Registry/key files also belong outside task workspaces in the managed parent
credential realm. They never enter a child, a model prompt or a result artifact.

A request is one newline-terminated UTF-8 JSON object, at most4096 bytes, with an
absolute five-second input deadline. Duplicate keys and extra fields are refused.
Fields are `version:2`, `service_id`, `node_id`, positive u64 `counter`, `request`, and lowercase
hex `mac`. The MAC is HMAC-SHA256 over the compact, recursively key-sorted JSON of
the first five fields. The node identity is authenticated with its registry key;
an operation cannot supply another node identity. The operation fields are:

| operation | required fields besides operation/workspace_id |
|---|---|
| acquire | lease_ms, minimum_generation |
| renew | generation, token, lease_ms |
| release/check | generation, token |
| observe | none |

The service authorizes the workspace before changing authority state. On first
authenticated use it creates every registered node's zero counter, then atomically
publishes a readiness record before granting leases. Interrupted bootstrap may
resume only while all existing counters are zero and no lease exists. Missing or
corrupt replay/readiness state after use fails closed; it is never reset to zero.
An additional private seal beside the registry binds service identity to the
canonical authority root. It is marked ready before any request can consume a
counter or grant a lease. With that external seal retained, losing the entire
authority state also refuses rebootstrap; another root cannot reuse the same
service identity. Losing both the seal and authority state is not covered: disaster
recovery must restore their consistent durable state, not reuse old credentials as
a fresh service. Wire v1 is refused; its earlier development evidence stays tied
to the older source, rather than being regraded as v2.
Registry membership changes currently require an offline migration design and are
refused rather than silently initializing a new principal.

Each node counter is locked and durably consumed before a lease mutation. Repeated
or out-of-order counters are refused. Lease contention is nonblocking in service
mode. A failed/unknown response does not authorize replay: the future client must
persist a new counter before sending again, inspect with a fresh request, or stop.
`observe` omits grant tokens; acquire/renew responses contain private grant material
for the parent, bound to the request node/counter. Do not display or pass those
responses to a model. Lost acquire responses can leave an unused lease active;
do not invent ownership from a local timeout.

SSH must authenticate the server with pinned host keys, disable agent/port
forwarding, and restrict the client key to the fixed server command and authority
paths. A node with a general shell under the service's account could read other
node keys; HMAC is not a replacement for this deployment boundary. No SSH keys or
server account settings have been changed by this development work. The stdio
protocol supplies authentication and replay checks, not transport encryption by
itself, and must not be exposed as an unauthenticated plaintext network service.

Eight native service process controls cover grants/renewal/release, impersonation, stale
owner/replay/out-of-order rejection, workspace restrictions, unsafe/shared keys,
lost/corrupt replay state, whole authority loss with retained seal, duplicate JSON
and bounded/truncated/timed-out input.
These use synthetic keys on one host, not a deployed SSH service or two physical
owners. Independent protocol/security review and full transport/runtime integration
remain open.

### Private client boundary (development)

`coordinator-client-init PRIVATE_STATE_ROOT PRIVATE_CONFIG` explicitly initializes
a new parent's private counter. `coordinator-client` with the same arguments reads
one bounded operation frame from stdin and performs one SSH exchange. These are
internal parent operations; no Lua/model tool exposes their grant responses.
Initialization cannot overwrite readiness or reset a used counter. Interrupted
initialization may finish only with the same binding and an unused zero counter.
Calls refuse missing/corrupt state and u64 counter exhaustion before transport.
Fresh initialization is only for a new principal; after losing all client state,
restore it rather than repeatedly trying counters against a running service.

Client config version1 has exactly: `node_id`, `service_id`, absolute `program`,
DNS/IPv4 `host`, numeric `port`, `user`, absolute `identity_file`,
`known_hosts_file`, `key_file`, and `seconds` (1–30), plus `version`.
SSH option paths are literal absolute ASCII paths without whitespace/expansion
syntax. Private credentials/pins reuse the existing owned, single-link private
file guard outside the state root. Program bytes, credential/pin digests and
config bind the counter state; changing them refuses until a separately designed
offline migration, rather than resetting the counter.

SSH uses no inherited environment or user config (`-F /dev/null`), a supplied
identity with no agent/password prompting, strict host-key checking against the
supplied private known-hosts file, and `HostKeyAlias=service_id`. Global host pins,
proxy/local commands, forwarding and control multiplexing are disabled. No remote
command string is constructed: the restricted server key must run the fixed
coordinator service command. This client does not provision or prove that account
restriction; it is a required deployment gate.

The client durably records an issued counter and request digest before spawning
SSH, then uses the existing bounded native SSH transport without a retry. Any
timeout, nonzero status, oversized/malformed response or service/node/counter/result
mismatch leaves `issued`, without returning a grant. Replies must match wire v2's
service and request identity; observe/check/release and grant shapes are checked.
Only a valid response followed by a successful private state save becomes returned.
An issued/unknown operation is not evidence of ownership or absence; a caller may
inspect with a fresh counter or stop. It must never replay the original envelope.

Six client controls use an explicit synthetic SSH program to check pre-send
durability, fixed argv/environment, lost response after service acquisition,
response identity/size/semantic refusal, changed pins, missing state, counter
corruption/exhaustion and transport timeout. They do not prove an actual SSH
handshake, remote forced command, two-host takeover or credential rotation.

An additional actual OpenSSH control now starts an owned unprivileged loopback
sshd with generated host/client keys, a private authorized-keys fixture, a fixed
ForceCommand and forwarding/TTY/user-rc disabled. The native client acquires,
checks and releases a grant; another authenticated principal receives generation2,
and the old owner is refused. Wrong host pins and a valid SSH identity combined
with the wrong node MAC key leave authority state unchanged. Arbitrary command
and private-file-read requests are replaced by the fixed RPC command, and direct
TCP forwarding is refused. Both SSH daemon and temporary key material are removed;
no existing user SSH configuration or authorized_keys is changed. Evidence:
`eval/evidence/native-coordinator-real-ssh-development-2.json` (one physical host).
This proves the local SSH boundary, not remote deployment or daemon takeover.

### Authority snapshot CAS and bulk transfer (development)

The parent-only service/client now expose `queue_observe`, `queue_read`,
`queue_publication` and `queue_publish`. This is a storage primitive; the daemon
still uses its existing local Queue. No remote scheduler or takeover is enabled.
A publication authenticates workspace, generation/token, expected revision,
publication ID, body byte count and SHA-256. The service holds the same grant
lock as acquire/renew/release through the queue record replacement. Snapshot,
new revision and receipt are in that one private file; there is no independent
receipt write that could report a missing snapshot as committed.

A successful duplicate ID with identical content and grant returns its original
receipt without another write. A changed ID/content binding or stale expected
revision refuses. After a lost response the client keeps `issued`; it spends a
fresh transport counter on `queue_publication` rather than replaying the old
transport request. A new owner may inspect an older publication receipt, but
cannot reuse that old generation to mutate the queue. Read returns the current
revision and a body whose bytes and digest the private client verifies before
marking the request returned. These CLI responses remain parent-private.

The control header is still at most4096 bytes. Only `queue_publish` accepts a
separate body of exactly the authenticated length (at most2 MiB), ending at EOF
within the absolute five-second input deadline. No temporary upload files or
partial staging objects are created. Payloads are canonical JSON objects; the
strict duplicate-key, collection and nesting checks remain. The default control
JSON parser keeps its existing1 MiB ceiling; only this bulk payload and its
bounded durable envelope use explicit larger byte limits. `queue_read` returns
a control header followed by the exact hash-bound payload. This preserves the
queue byte ceiling without expanding the control header or truncating tasks.

Bootstrap readiness is now version3 and binds the complete node/workspace grant
registry as well as service identity. Every granted workspace gets its empty
queue record before readiness. Once ready, a missing/corrupt queue is refused,
never initialized on demand. Earlier readiness versions and changed grants fail
closed; an explicit offline migration/rotation procedure is still required.
The external service seal continues to reject whole authority-tree loss while
it survives. Consistent backups and loss of all anchors remain separate gates.

At most256 publication receipts are retained per workspace. Capacity refusal
keeps all receipts and the snapshot unchanged; there is no automatic eviction or
counter reset. A durable checkpoint/archive protocol is required before this can
serve an unbounded always-on workload. Opaque snapshots remain a non-executable storage format. Typed snapshot job
validation is described below; shared reservations, authenticated node workspace
capabilities and recovery journal handoff still precede runtime dispatch. Passing a blob CAS control is not
proof of one cross-host claim, effect fencing, or physical takeover.

### Typed authority queue state machine (development)

A snapshot with `authority_version:1` uses the existing daemon queue record shape
(`version:1`, jobs, workspace, owner generation, node bindings and recovery).
The validator is shared with local Queue loads, preserving the existing job/input,
report-path and bounded-list checks. Local Queue now uses its declared2 MiB byte
limit for strict decoding as well as writing; the default control parser is not
changed. A boundary test round-trips exactly2 MiB and rejects one extra byte
without changing the durable record.

The typed marker is sticky: an opaque snapshot cannot be implicitly promoted,
and a typed queue cannot be replaced by an opaque blob. Changing its node-path
map requires explicit migration. The current publishing node/generation must
match queue/recovery ownership and its selected root path. This is a structural
binding to the authenticated publisher, not yet proof of provisioned canonical
paths, source/binary/plugin hashes, capabilities or account authorization.

New jobs start queued, without fabricated execution/result fields. Job ID,
inputs and enqueue identity remain fixed. A claim adds `invocation_id`, owner
node/generation/pid/epoch, session, start timestamp and request/token grants.
Invocation ID is SHA-256 over canonical JSON containing version1, workspace ID,
job ID and the fixed job specification (all fields except the explicit claim and
mutable result fields). These claim fields cannot change after dispatch intent
is recorded. The queue snapshot is persisted before a later executor may use it;
the executor connection is still pending.

Allowed transitions follow local behavior: queued stays queued, becomes running,
or is cancelled before a claim; running stays running or becomes returned,
failed, cancelled or unknown. Current-owner response/error/cancellation and
report metadata may be stored with the unchanged claim. Failed/cancelled claims
retain possible effects. On takeover, every old running claim becomes unknown,
preserving its old claim and all evidence except status/end/reason/uncertainty.
The new owner cannot claim the old invocation or report it as completed from
self-assertion. Terminal/unknown records are immutable and cannot be removed;
verified suffix work requires a new followup. Durable archive/checkpoint and
followup authorization remain separate required integrations.

The API continues to refuse stale grants before mutation. Publication lookup
remains available after takeover. These native state-machine controls do not
prove that the real daemon uses this store or that a disconnected executor is
fenced at every effect entrance. Do not enable takeover until those paths and
the shared resource reservations have been wired and physically verified.

### Finite authority reservation ledger (development, typed v2)

New typed publications now require `authority_version:2` and finite positive
request/token lifetime ceilings. They use the daemon's existing request-budget
version2 and token-budget version1 fields/semantics. A v1 typed snapshot remains
readable as retained history but is not writable or implicitly upgraded; a fresh
zero ledger cannot be attached to executed legacy history. Explicit migration
and archive/checkpoint remain required.

For each v2 snapshot, the service independently recomputes granted, refunded,
reserved and settled totals from every retained job claim and settlement. A claim
reserves its complete main+decision request allowance and token threshold before
publication. The counters supplied by the parent must exactly match this derived
history. Dropping ledgers, clearing reservations, inventing archives, overflowing
integer sums, disabling a ceiling or increasing it refuses without a queue write.
Lowering a ceiling retains previously issued obligations; it cannot undo them.
A new claim may only commit if both derived retained totals fit their ceilings.
This check shares the same grant lock, revision check and atomic snapshot receipt.

Only a returned job's typed native-provider request counters may return unused
requests. Counts cannot exceed the immutable per-claim allowances; the declared
refund must equal their difference. Token settlement must agree with native
usage metadata: only complete, non-estimated measured usage for a returned job
can refund unused tokens. Failed/cancelled/unknown execution retains its allowance;
measured failed execution can record usage without refund. Missing, estimated or
incomplete usage refunds nothing, regardless of response text. Terminal immutable
job history prevents a second settlement. A duplicate publication returns its
original receipt, leaving the budget unchanged; transport counters still advance.

A provider's terminal response may exceed a token threshold. The service records
the measured overshoot and resulting retained obligation even if already above
the ceiling, and refuses new claims. It does not discard the completed result to
hide past spend. These are request/threshold accounting rules, not proof of a hard
currency cap or a bound on every provider response's token usage.

Settlement source tags are a structural contract on the authenticated trusted
parent channel, not independent provider attestations. The future daemon adapter
must construct them directly from the native counters/usage, never from model
text or a child report's self-assertion. Model tools do not expose this private
RPC. Initial budget policy still needs binding to the provisioned workspace and
executor capabilities; real billing, whole-topology resource gates, runtime
enforcement and physical takeover acceptance remain open.

### Private provisioned node pins (registry v3, development)

Registry v3 adds `bindings` to each existing node entry, with exactly one profile
for each workspace grant. A profile pins the normalized absolute node root,
`runtime_source_sha256`, `binary_sha256`, `plugins_sha256`,
`capabilities_sha256`, `actions_sha256`, and finite request/token ceilings.
Runtime-source is the deployed harness source package, not the mutable job tree;
task input hashes remain separate job bindings. All nodes sharing a workspace
must register the same lifetime budget policy. Unknown fields, malformed digests,
relative/dot/empty path components, missing/extra scopes and divergent policies
refuse before bootstrap. This validates declarations; it does not resolve paths
or inspect files on another physical host.

V3 registry input is bounded at256 KiB, with at most16 nodes and16 grants per
node. Its version4 readiness binds the full private registry declaration and has
a512 KiB read bound. This supports a legitimate registry larger than64 KiB without
writing a readiness file that cannot be reopened. Legacy v2 retains its16 KiB
registry cap and readiness version3. Once initialized, a changed profile, policy,
node registry or downgrade refuses; no state is reset. A consistent migration/
rotation procedure remains required.

A v3-backed queue accepts typed authority_version2 snapshots only. Its
`execution_bindings` must exactly equal the private registry profiles for that
workspace, and its node-path map must match those pinned roots. Snapshot budget
ceilings may be lower than the registered policy, never higher. Each retained
claim must include `execution_binding_sha256`, the SHA-256 of its owner's
canonical registered profile. This field joins the immutable claim identity;
old-owner unknown/terminal evidence keeps the old binding through takeover.
Queue reads and publication-status lookups also validate the retained snapshot
against the pins. Opaque blobs and self-declared weaker profiles cannot bypass
the registered policy.

These authenticated registry checks are not hardware or provider attestation.
The future parent/executor adapter must verify its actual canonical local root,
runtime binary and source package, plugin/capability/action manifests and task
input bytes before dispatch, and keep private client state/keys outside job
workspaces. It must reject a changed profile after a cache restore. Legacy
registry v2 remains a development storage/auth interface; it is insufficient for
physical remote execution. Real daemon dispatch and effect entrances remain
local until local verification and the remote fencing path are complete.

### Private client v2 local root/executable preflight (development)

Client config v2 adds `local_binding:{workspace_id,profile}`. The profile has the
same strict registered schema. Before initialization or each request, the native
client requires the declared root to resolve to that exact canonical directory.
The client state directory and workspace must be disjoint. Client config, SSH
program, identity, host pins, node key and installed hrns executable must resolve
outside the job workspace; credentials still pass the existing private-file
owner/mode/link guards. Invalid local placement fails before state-file creation
or transport. Config v1 behavior remains unchanged and is insufficient for the
future physical daemon path.

The installed executable is streamed through SHA-256 with a64 MiB bound, owned
by root/current uid, executable, not group/world writable, and with one link.
Size/mtime/ctime are checked around hashing. Its digest must equal the private
profile binary pin. This checks an installed file, not in-memory loaded-image or
hardware attestation; coordinated immutable installation/rotation remains needed.
The job root and private material cannot be changed through a snapshot instead.

Requests must use the private binding's workspace. Publication bodies must carry
the exact checked local profile in execution_bindings. A nonempty read response
must also carry that same profile, in addition to existing byte/hash/counter and
service/node validation. A preflight refusal spends no transport counter; an
inconsistent received snapshot remains issued/unknown and is never marked returned.
The normal v3 registry → v2 client → enqueue/claim/read path has native process
coverage with a copied installed binary, actual canonical workspace and synthetic
SSH/credentials. This is one-host preflight coverage, not physical failover.

Runtime-source/plugin/capability/action files, their active engine configuration,
task input restoration/hashes, a pinned workspace descriptor through dispatch,
executor-side generations and direct native settlement still need integration.
No source/plugin/capability verification is inferred from a matching binary/root
alone. Daemon dispatch remains local until the complete path is implemented.

### Declared input check before a new client claim (development)

Private client v2 now preflights declared input bytes when publishing an owned
running job with general input bindings or a typed pipeline/harness/repair start.
It makes one fresh authenticated queue_read, requires the expected revision, and
distinguishes a retained queued→running claim from an already-running identical
invocation. This observation consumes a fresh transport counter, not a provider
request or a second claim; there is no retry of the publication. If observation
or input verification fails, the intended claim publication is not issued.

General input verification is shared with local daemon execution. Existing path,
file-count/serialized-map/aggregate-size bounds remain; each file is streamed
through the confined no-follow, single-link SHA-256 receipt path. Client per-file
reads use the declared4 MiB input ceiling. Typed start snapshot paths must match
their declared digest within4 MiB; their nested input bindings are checked with
the existing320/512-path schema bounds. Size/content changes, absence, symlink
or hardlink substitutions refuse before any execution reservation is saved.
This checks the bytes named by a declaration, not completeness of a job's input
selection, workflow validity or restoration of missing files.

For an identical already-running invocation, a legitimate edit to its original
inputs does not block status/stop publication. That branch does not authorize
another dispatch. A new or replayed invocation cannot use it to skip the queued
state. The server still atomically checks grant/revision/job identity and budget
when the actual publication arrives; another publication after observation makes
the expected revision stale. The client now retains its descriptor through the command as described below.
File/root changes after that command and before execution still require pinned
descriptor/input revalidation at the real executor boundary.

No remote daemon has been enabled. Restored input sets, runtime manifests/active
capabilities, authenticated private recovery handoff for resume, executor-side
fences and physical partition/late-result acceptance remain required.

### Local workspace descriptor identity through transport (development)

Client v2 now keeps the opened workspace descriptor for the entire command,
including authenticated observations, input hashing and publication transport.
The private client fingerprint includes that descriptor's device/inode pair.
A later CLI invocation opening a different directory at the same registered path
therefore cannot reuse old client state, even with identical path/config/binary.
V1 client fingerprint behavior stays unchanged. Existing v2 state from before
this fingerprint change needs explicit migration; no counter is reset.

Input hashing uses that same retained descriptor instead of reopening the path
after the queue observation. The client rechecks canonical path→descriptor
identity at initialization, command entry, before counter issue/transport, after
transport and before returned state. An inter-request substitution refuses before
another counter/SSH call. A substitution during a successful observation leaves
that observation issued and prevents the intended claim. If the server has already
applied a publication before a late substitution, the client leaves issued/unknown;
it does not erase the durable authority result or report the publication returned.
Native controls restore the original directory object, then resolve that saved
publication by a fresh-counter lookup without a second commit.

Device/inode identity is a local filesystem guard, not hardware attestation or
an eternally unique identity across deleted/recreated filesystems. Normal changes
to files within the same root remain allowed; an existing running job may still
publish status/stop. Retaining a directory descriptor also does not freeze file
contents. The executor must inherit/retain its own verified descriptor through
dispatch, revalidate actual inputs/configuration and apply generation fences.
There is still a remote-publication/filesystem race: a late change may be detected
after the server commits, which is why the result stays unknown and old obligations
are retained. No physical takeover or daemon execution is enabled by this guard.

### Local deployment material verification (client v3, development)

Client config v3 adds `materials` inside local_binding. It declares a root and
private manifest for runtime_source_sha256/plugins_sha256, and private JSON file
paths for capabilities_sha256/actions_sha256. The manifest/document bytes must be
canonical strict JSON and match the registered profile digest. Package manifests
have exactly version1/files, with at most1024 indexed relative names,4 MiB per
member and64 MiB per package; manifest input is capped at256 KiB. Dot traversal,
empty components, .git/.hrns and unbounded entries refuse. Package roots must be
canonical, outside/disjoint from the job workspace and client state; metadata
files must also stay outside those mutable areas and satisfy private-file guards.

Every indexed member is read using the retained confined package descriptor and
with_verified_reader, checking exact bytes/hash and stable single-link file
metadata before returning verified bytes. Missing, changed, symlink or hardlink
members refuse. Package descriptors and original manifest bytes are retained
through the command and rechecked at existing pre/post transport boundaries;
canonical capability/action documents (at most1 MiB each) are also reread exactly.
The client fingerprint includes package directory identities and material digests,
so replacing a package directory with an identical-byte copy cannot reuse old
state. A late material change after an applied publication leaves issued/unknown;
restoring the verified data allows fresh publication lookup without another commit.

V1/v2 behavior remains unchanged. V3 is an explicit new private configuration;
upgrades need consistent fingerprint/counter migration rather than reset.
Runtime-source profile hashes in this format refer to the canonical file manifest,
not an archive's raw hash. A trusted installer must bind that manifest to the
actual build artifact/provenance. Only indexed bytes are verified; completeness of
the package and build/source correspondence are not inferred.

Capability/action JSON matching is not proof the running engine adopted that
configuration or that an account effect is authorized. The physical daemon adapter must require client v3 and must
load indexed code via verified bytes, constrain its active plugin set, and compare
its actual native capability/action catalog with the verified documents before
dispatch. This material checker is connected to private client requests; it has
not enabled remote daemon execution or closed physical/resource acceptance.

### Runtime consumes ordered verified external plugin bytes (development)

Full Runtime now accepts parent-only `plugin_bindings` in its native Config.
This is an ordered array (at most256) of exact path/bytes/SHA-256 receipts for
the explicit --plugin selection. Each receipt names a canonical absolute path;
selected paths/order/count must match and duplicate canonical identities refuse.
Each external Lua source keeps the existing256 KiB ceiling and passes the
confined single-link verified reader before Lua sees it. All selected sources
are captured before any Lua initializer runs, and those exact UTF-8 text strings
are loaded in order. A later initializer's file is not reopened after an earlier
initializer can mutate it. Runtime cancellation is used during verified reads.

Native process controls invoke the real Runtime through --list-tools with empty
model fixtures: an earlier plugin replaces the next file, but pinned mode executes
the originally verified bytes. A wrong later receipt rejects before the earlier
initializer's write or workspace state creation. Order/count/duplicate selection,
changed code, invalid metadata and linked members refuse. Null/unset bindings keep
legacy lazy-read semantics; this is an explicit integrity mode, not a change to
ordinary unbound plugin behavior or a grant of execution authority.

The metadata is omitted from Config.to_json (Lua/model/delegated-child view).
Trusted native broker worker serialization explicitly retains it, so reloading a
same-parent worker cannot silently drop the guard. A real Config reload roundtrip
unit covers preservation and nondisclosure. The first version of that new unit
failed to compile because Args has no Default; it was corrected to use parse_from
before final gates. Non-Full configurations refuse this option.

This Runtime hook is not yet automatically derived from client-v3 Materials or
registered capability policy. It covers explicit external plugins only; other
Lua entrypoints/overrides and active native capability/action catalog adoption
remain separate required checks. Parent/queue initializer authority is also still
an integration gap: queued construction currently binds DispatchClaim after
Runtime::new_with_workspace_lock returns, while plugin initialization happens
inside construction. Before remote dispatch, seed the synchronous claim/fence
before any effectful initializer; do not infer that source integrity supplies
that authorization. Actual broker auth/model inference was not used in these
controls. No physical remote daemon path is enabled.

### Required next integration: authoritative queue publication

Do not attach a remote `check` to independent node-local Queue files and call
that distributed ownership. Today `LeaseFence::with_current` holds the local lease
lock through a queue write. A remote check followed by a local write loses that
atomic relationship; even two apparently identical caches can dispatch different
histories. The storage primitive above starts this boundary; the remaining integration must make the authority own queue revisions,
job claims, durable dispatch intents and reservations alongside its grants.

- Mutating queue publication must atomically check the authenticated principal,
  current generation/token, expected queue revision and stable publication ID at
  the authority. Retrying a lost response requires a fresh transport counter and
  a publication-status lookup; it must not create a second claim or dispatch.
- Node-local queue/workspace data is a verified execution cache. Before claiming,
  restore the authority revision and verify the registered node path, source/input,
  binary/plugin, capability/action-catalog and budget bindings. Preserve the local
  single-host path until that authenticated path is complete.
- Persist `running` plus the stable invocation/owner generation centrally before
  releasing a task to a node. On takeover, retain prior running work as unknown.
  Completion and publication from a lost owner cannot overwrite the new revision.
- A new owner needs authenticated recovery evidence, not merely the old report's
  self-asserted status. Existing S3 recovery also depends on private write intents
  and journal identity; define their credential-free private handoff before
  allowing a different node to verify that native step. Generic exec remains
  unknown rather than being replayed.
- Existing queue/job limits exceed the 4 KiB control frame. Preserve those product
  limits through a separately bounded, hash-bound bulk transfer contract; do not
  truncate tasks or loosen the control parser to make a small fixture pass.
  Bound incomplete transfers and retain failed-publication evidence.

Then connect the runtime effect fences, node executor generations and shared
reservations to that authority and test network loss/late replies before physical
two-host acceptance. Host-key/forced-command success alone cannot close these gates.

1. Add stable logical workspace and node identities to queue records without
   changing same-host execution. Workspace ID binding, legacy migration and
   operator-selected node provenance are implemented. An explicitly selected
   node now records its canonical local workspace path in a bounded
   `node_bindings` map and refuses a changed binding before grant acquisition;
   local process-generated node names do not fill this map. This record is
   still unauthenticated and the queue's single `root` binding remains active.
   Node authentication and the distributed path mapping remain open.
   Verify that two different local paths cannot silently claim one logical
   workspace.
2. Implement the coordinator and generation checks for local-only jobs first.
   The Full build now has an isolated durable coordinator record core in
   `src/coordinator.rs`: per-workspace locked compare-and-swap grants, bounded
   server-clock leases, random owner tokens, monotonic generations, renewal
   only by the current unexpired owner, token-free observation, and a read-only
   current-grant check using the server clock. The grant can start above an
   existing queue generation, and workspace identities up to the queue's
   64-character limit are accepted. A concurrent
   contender test grants exactly one node; restart/expiry/stale-renewal tests
   pass. The persisted record is validated before observation or mutation:
   generation zero has no owner or deadline, and a positive generation requires
   a valid node, positive deadline and lowercase 64-character hex token;
   extra or missing fields fail closed. The local daemon consumes this grant
   and uses its generation
   in the queue. A background renewal failure cancels the running job; failed
   lease checks stop the daemon before further queue dispatch or settlement.
   After an unclean owner death, a contender waits for the previous lease to
   expire and then retries the locked grant. Invalid records fail closed.
   Recovery and claimed jobs record the effective node identity, including
   the implicit local node, consistently with the lease.
   There is no authenticated network transport or cross-host ownership.
   Queue/TUI/Web active-parent status also requires a matching unexpired local
   lease in addition to the held file lock; a stale lock holder is not shown
   as an active parent.
   The token-free `owner_lease_active` status also lets Full TUI distinguish
   a dead prior owner whose lease has not expired from a fully stopped parent.
   The queued Runtime now also checks the grant at its native `host.write`,
   `host.exec`, `host.delegate`, `host.inspect_artifacts`, `host.check` and queue
   report/intent entrances. A test releases the lease while the queue claim
   remains live and confirms subsequent write and exec are refused. The local
   lease file cannot fence an already sent external effect, and other native
   entrances still need an audit.
   Owner-controlled queue mutations now recheck the grant under the queue
   write lock and hold the local coordinator lock through the guarded queue
   replacement. This closes the observed same-host lock-wait gap; it does not
   provide a cross-host fence for external effects.
   Queued Runtime follow-up submissions use the same local lock order for all
   five native queue paths, and hold the grant lock through their durable queue
   publication. A released grant rejects another follow-up. Snapshots prepared
   before publication may remain, and remote effects still need reconciliation.
   Full's `hrns coordinator-status ROOT WORKSPACE` reads an already initialized
   private coordinator record and prints only workspace ID, generation, node ID
   and deadline. It does not create state or expose the owner token. This is
   observation only; the command itself does not grant or renew leases.
   Local generation checks are implemented. The daemon also reads the current
   queue claim synchronously before broker startup and again immediately before
   runtime dispatch, so a claim already revoked at those boundaries cannot
   start work. The 100 ms cancellation watcher still covers work in progress.
   There is no remote coordinator, lease, or atomic fence across this read and
   a later external effect; this is not a cross-host dispatch guarantee.
   Inject owner death, lease expiry and network partition; prove a stale owner
   cannot publish a result or dispatch a new child after it loses its grant.
3. Extend generation checks to Docker and SSH dispatch, then browser and cloud
   intents. Distinguish an attempted effect from a verified one. Preserve
   unknown outcomes and independently reconcile before a suffix.
4. Run two physical hosts against one queue with a real bounded job and a
   forced owner loss. Verify one claim, no duplicate external effect, correct
   unknown or continued status, and usable standby takeover. Measure both
   parents and all children. Register and push any model evaluation plan before
   inference, and retain failed attempts.

Until these gates pass, report the feature as same-host redundancy only.

### Local provisioned startup adoption (development)

Full's private deployment_client can use the existing parent grant object
{generation,client,authority}. This connects local publication/enrollment/registry
readiness to the ordinary native Runtime and its existing material/native-policy
checks. Client SHA, verified generation receipt and selected registry node/key/
workspace/profile must agree; tracked client and authority must already be ready.
The startup checks precede indexed Lua initialization and repeat at catalog
acceptance. They never initialize missing state, restore registry files, send an
RPC, acquire an owner lease or dispatch a remote worker. An issued client or lost
required state refuses. No transport keys are retained by the startup grant.

The queued parent refuses a deployment_client reference changed after parent
startup, as it does for parent_deployments. The map/reference is private and
contributes to policy identity; this does not attest any other live private
configuration field. Adopted bindings are retained at the existing native effect
checks after startup, with a terminal per-invocation invalidation latch. A bounded
metadata cache skips unchanged byte scans only after complete validation and a
stable before/after input set; changes revalidate hashes/readiness. This relies
on local stat/ctime semantics and is not background polling or an atomic fence
with external effects. Authenticated grant renewal, remote independent adoption
and two-physical-host fault acceptance are still required. Local readiness and successful model completion
must not be relabeled as distributed ownership or worker deployment.

### Optional authenticated lease at native Runtime gates (development)

A private deployment_lease:{lease_ms,minimum_generation} is part of v3 execution
policy, omitted from model/child configuration and retained by trusted workers.
Only an explicitly provisioned {generation,client,authority} startup may acquire.
Snapshot preparation performs no RPC; adopted catalog-only, read-only/no-exec
and tool-server startup cannot acquire. Policy drift fails before transport.

Native acquire/renew sends the local profile_sha256. The authenticated service
requires registry v3 and exact selected node/workspace profile agreement for
these bound requests before lease mutation. Unbound legacy RPC remains supported
as a distinct control/storage interface; this is not remote executable/hardware
attestation. Private generation/token are never model-tool results.

The adapter serializes its own RPC outside the deployment revalidation, checks
returned client state afterward and refuses issued state under the client counter
lock. Request intent precedes transport; response loss is retained and never
retried on restart. Gate-based renewal occurs at half the conservative local
interval. The interval begins before request preparation, includes IO/verification,
and is checked before intent/send and after response/verification. macOS uses
CLOCK_MONOTONIC and Linux CLOCK_BOOTTIME to count suspend time; unsupported/error/
regressing clock observations refuse. Actual sleep/clock-rate/partition behavior
on two physical hosts is still an acceptance gate.

Expiry does not reacquire or rescue this invocation. In-flight effects can
continue and are not atomically fenced. No background renewal, destructor RPC or
automatic release exists: remote ownership may survive local failure until its
server deadline. A client-only {generation,client} reference now permits adoption without a local
authority copy, but only with the execution-bound lease policy and authenticated
profile-bound acquisition before indexed Lua. Own enrollment/material checks
remain local; service state is not read through the worker's filesystem. Shared
parent-across-jobs ownership and remote worker dispatch remain separate adapters.
This is an opt-in ownership guard, not automatic queue takeover/worker dispatch.
