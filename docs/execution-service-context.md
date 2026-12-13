# Execution service context checkpoint

A generic external `exec` tool cannot imply that every backend behaves like a
persistent local shell. This is an observed integration gap, not a new permission
request or a change to the frozen task criteria.

For the current pinned Docker workspace service, zero-inference real-container
checks establish:

| Property | Observed behavior |
| --- | --- |
| Writable workspace files | Persist between tool calls in one parent-managed workspace |
| Generated workspace executable | A small Rust program compiles and executes successfully |
| `/tmp` files | Disappear between calls |
| `/tmp` executable | Execution is denied (exit 126); mount is explicitly noexec |

The service creates a fresh container per command, with cwd `/workspace` and a
shared bounded workspace volume. These facts apply to this adapter/profile, not
to arbitrary external services or virtual commands intercepted by another parent.
No extra mount or permission was needed for the successful workspace workflow.

A separate real-worker synthetic roundtrip confirms that the complete recursive
listing remains in outgoing Responses history after a README read, including
nested paths. A repeated list result also remains visible. This checks worker /
parent request assembly, not whether a live model follows or uses that evidence.
It does not indicate lost listing output as the cause of rediscovery.

The latest guidance-only Rust attempt returns honest partial completion but leaves
required implementation work unfinished after spending seven commands on checks.
Its handoff reports execution-permission problems. This does not prove every
failed command had the same cause: raw command arguments were not retained, and
the runtime restriction is established independently by the trusted probe.

## Explicit parent-memory integration

`control.executor.docker_execution_memory()` now returns a compact, model-visible
JSON fact string for this per-command Docker adapter. It includes the guest cwd,
fresh-container behavior, workspace persistence, fresh `/tmp`, its noexec mount
flag, and network mode. It contains no host paths, credentials or
project-specific facts. This is ordinary task-v1 `memory`, not a new protocol or
worker permission. Other backends must supply their own accurate context.

```python
from executor import docker_execution_memory

# Select entries within task-v1's existing 16-entry / 8 KiB memory limit.
task["memory"] = selected_memory + [docker_execution_memory()]
```

Workspace execution is deliberately unknown by default. After validating the
actual mount, a caller may use `workspace_executable=True` or `False` to describe
whether that filesystem permits direct execution. This does not promise that any
binary format/runtime is supported. `/tmp` noexec is a mount property, not a ban
on interpreters reading data there. Do not infer facts for arbitrary bind mounts
or silently evict selected memory to make room.

When workspace execution is explicitly validated as true, the context also names
`executable_output_directory="/workspace"` and gives general compiled-probe
guidance: place executables there instead of noexec `/tmp`, compile and run in
one call when using temporary inputs, and distinguish command-created files
from direct write/edit evidence. Unknown or false workspace execution advertises
neither an executable output location nor that advice. No mount permission is
changed. This addresses repeated model-reported `/tmp` execution refusals;
it does not establish that the model will use the information.

The [updated qualification](../eval/evidence/executable-output-context-development-1.json)
uses the actual supplied output-directory field to compile and execute a Rust
probe in the ARM64 service, separately confirms `/tmp` refusal and temporary-file
lifetime, and checks that supplied context cannot grant execution authority.
The worker binaries and dependencies remain unchanged.

The [first prospective observation with this explicit output location](../eval/evidence/executable-output-context-live-interpretation-1.json)
passes the original seven Rust repair cases and returns a normal completed
outcome in ten requests / 31,440 tokens. The final action uses structured
`plan.finish` without updating plan items. Usage, model/route receipts and owned
cleanup qualify. Previous partial and failed observations remain unchanged.

The model reports successful focused behavioral checks, but retained executor
metadata has opaque shell families and exit codes rather than shell content.
This does not independently authenticate the exact checks it observed. A
[curated model-authored probe](../eval/evidence/source-snapshots/executable-output-context-live-probe-1.json)
is separately reproduced: its unchanged assertions fail against the original
sources and pass against the repaired sources under edition 2024, matching the
existing external grader. Initial reproduction omitted the edition and failed
to compile both sources under default 2015; those diagnostic failures and the
first diagnostic's missing receipts are documented in the
[supplementary record](../eval/evidence/executable-output-probe-reproduction-development-1.json).
This is a post-run corroboration, not reconstructed live execution evidence,
a causal comparison or a stable success rate.

The development runner accepts opt-in `execution_context_profile` equal to
`docker_workspace_v1` for its tested tmpfs workspace. It prepends the fact string,
records its hash, and checks first-request visibility before inference. Unknown
profiles are rejected before a run. Without the option, existing memory behavior
is unchanged. A synthetic real-worker test confirms receipt even when write/exec
are denied; an attempted `exec` still fails without invoking the execution service.
The runner's enabled/disabled wiring also has zero-inference actual-container
coverage. No Rust/Lua, dependency, authority or budget change is required.

The first preregistered live pair with this context is now complete on unchanged
worker `218832...`: Rust repair passes seven external behavioral checks and
finishes normally in 6 requests / 14,050 tokens; the correct no-change control
passes four checks with source unchanged in 4 requests / 6,336 tokens. Each ran
once under the existing 12-request / 48,000-token threshold / 180-second limits.
Both have complete non-estimated usage, matching model/route receipts and
confirmed cleanup. Rust's own verification is successful compilation; behavioral
checks are external grading. The control inspected files without running tests.

These observations support continuing with the explicit parent context but do
not establish causal improvement or repeatability. The guidance-only failure is
retained. No fixture paths, expected repairs or presumed missing manifests are
included in these service facts. No new worker build, Pi/resource measurement,
source-read qualification or fresh OpenCode reference follows from this pair.
See `eval/evidence/execution-context-feedback-interpretation-1.json` and its
individual registration/report files.

## Fresh-child scenario integration

The protected recovery supervisors accept optional bounded `parent_memory`.
They copy the selected entries into both children and append the recovery note,
without resetting shared request/token allowances. Oversized combined memory is
rejected rather than dropping a selected entry. When context is supplied, each
child's first model payload must contain the exact objective and selected memory
before the provider is called. Observations are reported per invocation.

`run_handoff_development.py` accepts `docker_workspace_v1` only for the ordinary
Docker parent-handoff scenario. It rejects that profile for lost-reply scenarios:
their virtual `effect` commands do not create Docker containers. Generic selected
memory can still be passed through the supervisor API, but a live runner profile
for that mixed backend needs an accurate service description of its own.

These changes are evaluation-parent integration, with no worker, dependency or
permission change. Synthetic real-container recovery controls establish delivery
and shared-budget mechanics, not live-model recovery quality on worker218832.

Evidence: `eval/test_execution_environment.py`,
`eval/evidence/execution-environment-diagnosis-development-1.json` and
`eval/evidence/discovery-guidance-feedback-interpretation-1.json`.
