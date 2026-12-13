# Managed live Lua modules

Opt-in live modules implement the activation/rollback stage of the independent
candidate pipeline. They use the same `hrns.tool`, `hrns.on` and schema helpers
as ordinary extensions. Offline real-worker controls exercise Minimum editing,
independently validating and activating the actual Standard workflow module.
One bounded live repair passes the registered development checks. A separate
live Standard parent/child repair also passes its versioned case; a combined
parent/self-extension run and broader autonomous improvement remain open.
Version-scoped Pi offline resource measurements are available below; full
deployment resources remain open.

## Dogfooding acceptance target

The intended product loop starts with Minimum and uses hrns itself to edit or
extend Standard through the public Lua API. A parent may delegate bounded work to
another real hrns process, retain selected memory from its result, and continue.
Parent recovery does not replace the requirement for a capable Standard worker.

Acceptance requires a live-model run, not only scripted model responses:

1. Freeze an independent behavior suite and a held-out task before editing.
   The editing worker cannot change the validator, its checks or acceptance rules.
2. Have Minimum diagnose a concrete Standard defect and write a Lua candidate.
3. Validate the exact source in a separate, bounded execution environment.
4. Activate the accepted candidate at a safe batch boundary without restarting
   the running worker. Preserve task memory, progress and remaining budgets.
5. Have the model observe the new revision and use its changed behavior on the
   held-out task. A version notice alone is insufficient evidence of improvement.
6. Exercise a defective candidate and demonstrate rejection or rollback while
   retaining a truthful record of effects and resource consumption.

Record task acceptance, regressions, requests, tokens, elapsed time, aggregate
parent/child/validator RSS and PSS, and filesystem writes. Compare Standard's
independent task quality with the pinned OpenCode baseline separately. Offline
controls already cover the mechanical edit/validate/activate path for the actual
workflow module; they do not establish autonomous improvement or model parity.
Cross-invocation promotion remains an explicit external-parent decision: a
process-local approval or active version is not automatically trusted next run.

The external deployment path also has an offline end-to-end control:
`eval/prepare_workflow_dogfood.py` builds a scratch Minimum worker image and a
separate pinned Node validator image. `eval/probe_workflow_dogfood.py` supplies an
operator-owned startup adapter through the worker's read-only input mount. Only
the workflow source/work products are editable. The executor accepts only the
fixed workflow validator; model credentials and Docker access stay outside both
worker and tool containers. This adds no worker runtime dependency.

The control repairs the real workflow under five synthetic model responses,
obtains the independent nine-check receipt in a separate tool container, observes
the activation notice on the next inference request, records two preserved
pending/in-progress items and selected parent memory, and returns partial with
the original request/token/command budget charged. The worker has 64 MiB and the
tool container 256 MiB limits, no swap/network, read-only roots and bounded tmpfs.
These are configured limits, not measured consumption. Prior container handoff
and shared-workspace controls still pass. See the
[raw transport control](../eval/evidence/workflow-dogfood-transport-development-2.json).
The editing decisions are still synthetic; this does not establish live
autonomous repair or an independent held-out score.

### Bounded live repair checkpoint

The separate live run now uses the real model (`gpt-6-luna`, low effort), not
fixture-selected editing decisions. Attempt one failed: two incorrect candidates
were rejected, then an over-limit validator callback interrupted the RPC pump
before a terminal result. That raw failure is retained. The next registered
iteration supplied the public state-type reference and a known policy-refusal
path. It used nine requests and 38,082 measured tokens with no terminal overshoot;
the model repaired the actual workflow, passed all nine independent checks,
activated the exact candidate, saw the revision notice, and returned partial.
The withheld multi-item merge/partial check passed after the editor exited, and
all worker/controller/tool/grading/workspace cleanup was confirmed.

This is one repair of a restored historical regression, not general autonomous
coding quality or OpenCode parity. Memory and original plan statuses were verified
at the recorded post-activation observation. The model subsequently attempted
`plan.finish` before using structured `finish`; the final plan was not separately
captured, so preservation after every later callback is not established by this
run. That completion-schema mismatch is corrected in the subsequent source
revision: task-mode plan schemas offer bookkeeping updates followed by structured
`finish`, while durable sessions retain the string completion field. The fix has
offline regression controls and is included in the ARM64 worker qualified in
[the direct boundary checkpoint](history/boundary-evaluation.md). That worker has live
boundary-task observations, but this dogfood case has not been rerun on it. See the
[live interpretation](../eval/evidence/workflow-dogfood-live-interpretation-2.json)
and retained first failure. No candidate is automatically promoted into canonical
Standard or trusted across invocations.

Enable one managed module with `--live-plugin relative/path.lua` together with
`--candidate-validator /outside/validator.json`. The validator requires the existing
write/exec authority and isolated executor, as described in
[candidate validation](candidate-validation.md). The initial module is explicitly
trusted operator code, read once before the model starts through normal confined
workspace access, bounded by 16 KiB and the configured file limit. Ordinary
`--plugin` startup extensions keep their existing trust model.

Minimum exposes these public Lua APIs when configured:

```lua
local checked = hrns.check_candidate("next.lua")
if checked.accepted then hrns.activate_candidate(checked.candidate.id) end
local status = hrns.live_status()
-- hrns.rollback_candidate() queues restoration of the previous module.
```

Standard also registers `activate_candidate`, `rollback_candidate` and
`live_status` tools. Validation does not activate anything. Activation accepts only
a process-local handle held in Rust's independently validated cache; it never reads
the mutable candidate file again. Live configuration is not forwarded to delegated
process children, which retain their separately configured startup harness.

```mermaid
flowchart LR
  A[Edit candidate] --> B[Independent checks]
  B --> C[Exact source in Rust cache]
  C --> D[Queue activation]
  D --> E[Completed batch boundary]
  E --> F[Stage initialization and migration]
  F -->|Pass| G[Publish registrations and version notice]
  F -->|Fail| H[Keep current module]
  G --> I[Previous module retained for rollback]
```

## Activation and failure behavior

Requests are queued, with at most one pending request and 16 requested changes per
process; Lua configuration cannot reset these counters. Activation of the already
active handle is a no-op. The controller retains the current and immediately
previous compiled module, and rollback restores the previous module's own state.
The epoch also advances for rejection notices; the active ID stays unchanged when
staging fails. Active/previous module state is process-local, not a disk promotion
or portable approval for another `-p` invocation.
Repeated activation/rollback cannot reset the provider, command allowance,
effects, original task/memory, Lua instruction count or Lua memory limit.

Changes occur before a root request or after its complete tool batch, never
between calls in the batch. Native nesting counters also defer changes during
nested baseline model calls/research and managed callbacks. Failed callbacks
suspend further managed operations until a boundary. A batch that changes the
module cannot finish immediately: the model must first observe the notice. A
factual system message records the old/new IDs and reason; every prepared request
also receives the current live revision in its budget advisory. State retains the
original task, selected memory, conversation, effects and remaining budgets.

The candidate is initialized in a separate environment in the existing Lua VM.
Its libraries are copied, dynamic loading/OS/IO/debug access is absent, and host
actions, provider calls and stateful helper calls are disabled during
initialization/migration. Even a caught forbidden-action error rejects staging.
Initializers/migrations have an additional one-million-instruction hook budget,
charged against the original cumulative Lua allowance. Syntax, API, schema,
namespace, migration and initialization errors retain the current registrations.
Publication prepares all registries first and performs no callback/yield during
the logical switch.

Runtime tool/hook/policy errors trigger rollback at the next permitted boundary.
Failed request hooks/exports rebuild the request using the restored schemas and
hooks before inference. A failed completion hook defers completion until rollback
can be observed. If no previous module exists, the failed module is uninstalled.
Actual writes/commands/model calls remain recorded and charged; rollback never
undoes or replays them. Exhausted global resources can still stop the invocation
with a truthful failed/cancelled handoff rather than continuing the old module.

## Module API and state

Register tools and hooks during initialization. Their handlers, metadata and
hook lists are frozen for publication. A module may replace its own registrations
but cannot collide with unrelated baseline tools or exports. Core helpers cannot
be replaced through the managed API. The supported policy exports are
`return_tools`, `inspection_feedback`, `skill_context` and `memory_context`.
This supports Standard's workflow and tool/skill modules; arbitrary replacement
of the scheduler, loader or host is outside this API.

Keep the managed copy separate from the builtin copy. For example, use Minimum
plus a managed `workflow.lua`, or omit `workflow` from Standard's explicit
`--extensions` list when managing that module. Source that reads persistent state
or performs host actions at load time needs lazy callback initialization instead.

```lua
local h = hrns
h.live_state = { calls = 0 }
h.migrate = function(old, versions)
  return { calls = old.calls or 0 } -- pure, bounded migration
end
h.tool {
  name = "inspect_policy", description = "Inspect the current policy counter.",
  parameters = h.object({}),
  run = function(_, ctx)
    h.live_state.calls = h.live_state.calls + 1
    return { calls = h.live_state.calls, depth = ctx.depth }
  end,
}
```

`live_state` is JSON data bounded at 8 KiB. If a candidate defines `migrate`, it
receives a copy of the previous module's data and version metadata and must return
a table. Otherwise that data is carried forward. Migration cannot mutate the
retained previous module. Lexical upvalues and arbitrary shared task-policy fields
are not a portable migration format. Rollback restores the previous module's own
data while keeping current task progress and factual effects.

Callback arguments/results are bounded JSON copies (2 MiB, depth 24, 8,192 nodes);
cycles, executable values, non-finite numbers and invalid keys are rejected.
Context changes apply only after successful callbacks. Task identity, depth,
original task/memory anchor, conversation, system prefix and revision are protected
from context-copy replacement. Request hooks can edit the request copy. Tools
declared `finish_bookkeeping` cannot silently perform workspace/model/command
actions: the host accounting stamp detects them, fails the call, retains actual
effects and rolls back. Limits include 32 managed tools, 32 hooks, 64 KiB module
metadata, and a 60 KiB combined function-schema envelope.

## Trust and measurements

This is transactional registration of trusted Lua, not an adversarial extension
sandbox. Active callbacks retain the parent's authorized host capabilities. Lua
hook limits are not an uncatchable hostile-code wall-clock boundary; external
process/container limits and deadlines remain necessary. Independent checks must
exercise the intended managed behavior and relevant failure paths, not just
accept syntax or trust the model's assessment. Passing a finite test suite is not
a general safety proof. Rollback does not restore shared PRNG state, external
effects, arbitrary files or every piece of application state.

No new worker dependency, VM, watcher thread or automatic file polling is added.
Lua allocations remain under the original shared VM ceiling; bounded Rust copy
buffers and the source cache add optional overhead. `state_bytes` in live status
measures encoded module data, not RSS. Full parent/provider/tool deployment
resources require separate measurement.

`live_status().requests_remaining` is the remaining live-change allowance, not
the model request budget. Use `host.budget_status().requests_remaining` for model
requests. An activation rejection also advances the revision-notice epoch while
keeping the old active ID; an epoch change alone does not establish activation.

The [generated inspection-source controls](../eval/evidence/inspection-rollback-migration-development-1.json)
qualify five actual Minimum scenarios with synthetic decisions: requested
rollback, successful state migration followed by rollback, a throwing migration,
a forbidden migration write caught with `pcall`, and a tool failing after one
applied write. Retired tools are rejected even when explicitly called. The old
state survives rejected/caught-forbidden migration and is restored on rollback;
the applied file effect remains exactly once. Selected memory, pending plan and
model allowance survive. Only the requested-rollback case uses the unmodified
model artifact; other cases append explicit test-only fault/state callbacks.

These variants pass the fixed functional validator before runtime transitions.
This demonstrates why functional acceptance and runtime migration/failure guards
are separate: it is not approval of every future tool or state transition. No
real-model rollback decision, adversarial Lua isolation, file undo or general
effect-replay guarantee is inferred from these finite controls.

The registered Pi Zero2 W probe used release workers from `ab6c9a5` and passed
12 offline trials (30 real worker lifetimes). Standard's sampled simultaneous
worker RSS was 3.90–3.95 MiB for parent/child delegation and 4.32–4.70 MiB for
live validation/activation. The latter uses two sequential validation workers,
with at most two workers alive simultaneously. Including the Python measurement
controller, sampled RSS reached 23.44 MiB. These are observed ranges under frozen
responses, not hard bounds or live-model latency/quality results. PSS, individual
HWM, tmpfs storage and exclusions are retained in the
[resource interpretation](../eval/evidence/pi-zero2-managed-parent-interpretation-2.json)
and its raw report. SSH, OS/kernel, real provider/broker and external tool
deployment are outside these process sums.
