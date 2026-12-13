# Extension state and completion hooks (Lua API v1)

Extensions receive `ctx.state` in tool callbacks and `state` in hooks. This is
session data, not a permission or budget authority. Use `hrns.array` for JSON
arrays. Do not store executable values or cyclic data. See [lua.md](lua.md) for
the full public API and [live-modules.md](live-modules.md) for managed changes.

Common fields:

| Field | Type and meaning |
| --- | --- |
| `id` | Session identifier, a string |
| `depth` | Nested agent depth, a number; absent is treated as root depth zero |
| `task_prompt` | Original encoded task objective and selected parent memory |
| `messages` | Conversation array; entries include role and content/tool fields |
| `plan` | Optional workflow-owned array of objects with id, description, status and optional evidence |
| `task_outcome` | Optional **table**, containing the structured `finish` arguments |

`task_outcome` has fields `status`, `reason_code`, `summary`, `handoff` and
`changed_paths`. Its `status` field is a string: `completed`, `partial`, `blocked`,
`failed` or `cancelled`. The enclosing outcome is not a status string. It is
absent before a task return is proposed. The built-in task tools clear it before
the next model request and set it when a valid root `finish` call proposes a
return. Inspect optional values defensively: ordinary sessions and nested loops
may have no task outcome.

`before_finish(state, text)` runs after a proposed final response or completing
tool batch. A string return asks the loop to continue; nil permits other gates
to decide. Permission checks, observed changes and final result validation still
belong to Rust. Hook errors and repeated deferrals are bounded failure paths,
not successful task completion. Do not change an outcome to fabricate evidence.

The Standard plan uses pending/in_progress/done/blocked statuses. Updating an
item by id retains unmentioned items; done and blocked require evidence.
This is workflow data, not proof that the original task has been accepted.

Managed activation preserves the original task, selected memory, conversation,
effects and remaining budgets. Only the module's bounded `live_state` is its
explicit migration format; lexical variables are not automatically migrated.
Rust-owned capabilities, credentials and counters cannot be reset by Lua state.
