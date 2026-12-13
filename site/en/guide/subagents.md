# Subagents and parallel work

Select the `subagent` extension in Standard or Full to isolate research in a separate conversation or work in independent directories in parallel. For example, if `api/` and `cli/` are independently buildable directories in the workspace, you can assign one child to each.

```sh
hrns --preset full --root . --extensions +subagent \
  -p "Assign one child each to api and cli to check the instructions in their respective READMEs"
```

## Choose a tool

| Tool | How it runs | Suitable work |
| --- | --- | --- |
| `subagent` | A separate read-only conversation runs sequentially in the same process. | Investigate files and return findings with references. |
| `delegate` | The parent waits for one child process and selects its memory, permissions and limits. | Run one bounded task and inspect its result before proceeding. |
| `subagents` | One hrns child runs in each existing subdirectory, in parallel. | Independent edits or checks that do not compete for the same files. |

A `delegate` child needs a configured isolated executor to run commands. The `subagents` tool requires command access in the parent, available child processes and `max_subagents` greater than one. Children share the parent's inference budget. Raising the concurrency limit does not increase the total token allowance.

## Inspect the results

Each `subagents` task takes a directory, an objective and an optional check command. The parent runs the check in that directory and records its exit code. A failed check goes back to a child once with its output. Once all children have completed and their specified checks pass, hrns returns the children's reports together. For a task without a check, you have only the child's assessment to go on.

## Run the same operation many times

For many URLs or records that need the same procedure, use Lua workers with [hrns fan](../ops/fan) in Full. To request a read-only second opinion from an external Claude Code or Codex CLI, sign in to the respective CLIs and start a Full parent session with `--extensions +external_agents --access full`. The `/consult` command uses the clients' own connections. Their token usage is outside the hrns parent's budget.
