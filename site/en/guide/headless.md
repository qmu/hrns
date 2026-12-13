# Headless runs

Use `-p` from a script or CI job. hrns processes one instruction and exits. In text mode the final reply goes to standard output and progress goes to standard error. The process does not wait for interactive confirmation.

## Pass an instruction and read the result

```sh
hrns --root . --read-only -p "Find out how to run this project's tests"
hrns --preset full --root . --session review --json -p < task.txt
```

With no prompt argument, `-p` reads UTF-8 text from standard input. Add `--json` for one JSON event per line on standard output. Check both the process exit code and the reported outcome. For an ordinary text reply in Standard or Full, the `done` event reports `answered` and the final `result` event reports the run status. If the task requires passing tests, also inspect the command that ran and its exit code. See [Observability](../ops/observability) for usage measurements.

### When a run stops early

With `--json`, read the `status` in the final `result` event. If a budget or policy stopped the run, the preceding `agent_outcome` also gives a `reason`.

| Example reason | Meaning |
| --- | --- |
| `local_request_limit`, `local_turn_limit` | The invocation reached its request or turn limit. |
| `quota_exhausted` | The parent broker has no request or token allowance left. |
| `admission_halted` | The parent has stopped accepting requests, for example because usage is unresolved. Inspect the parent's records. |
| `approval_required` | The selected policy stopped an action that needs confirmation. A headless run exits immediately. |

A nonzero exit can leave earlier edits in place. Inspect the workspace diff before retrying.

## Continue saved work

```sh
hrns --root . --session review --continue -p
```

Ordinary conversations are saved in `.hrns/` under the workspace. Use the same workspace and session name with `--continue` to resume without supplying a new instruction. In Standard and Full, the `compaction` extension supports `--compact` to summarize the history. Summaries can lose detail. Enabling `recoverable_compaction` before compaction lets the same session retrieve passages saved during compaction. See [Configuration](../reference/config).

## Call hrns from another program

- In Full, `hrns --rpc --root DIR` exchanges JSON lines over standard input and output. Wait for `rpc_ready`, then send a request such as `{"id":1,"method":"turn","params":{"prompt":"Summarize the README"}}`. It processes one turn at a time in a single session. Use `status` to inspect it and `shutdown` to exit.
- To submit a bounded child task, pass a task document to `hrns --root DIR -p --task FILE`. The child uses ephemeral state and returns a single `task_result`. A supervising process can also pass the document through an inherited pipe with `--task-fd FD`. See [Subagents](./subagents).
- To run file operations and commands on another machine, set `environment_command` to an argument list such as `["ssh","build-host","hrns","env-serve","--root","/srv/work"]`. Inference and authentication stay local. If the remote environment fails to start, the run stops.
