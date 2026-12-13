# Queues and the daemon

Use a Full queue to keep work running after you close the terminal. A parent process takes jobs from the queue and runs them in order with the workspace and permissions you selected.

## Schedule work from the TUI

```text
/queue --id inventory --in 10m Make an inventory of the documents in this workspace.
/jobs
/job inventory
```

Omit `--in` to make the job eligible immediately. The TUI uses a private queue for the workspace and starts its parent on first submission. The parent stays up when the TUI closes. You can also inspect the job in the Web interface's Queue view.

## Run a parent explicitly

Choose a queue directory outside the workspace and create its enclosing directory first. In this example the project and operator files live in separate directories. Set up the model connection in the environment that starts the parent.

```sh
hrns --daemon /operator/hrns-queue --root /path/to/project
```

Save the following as `/operator/job.json`.

```json
{"id":"inventory","prompt":"List the documents in this workspace."}
```

From another terminal, submit the job and inspect its result.

```sh
hrns queue /operator/hrns-queue enqueue /operator/job.json
hrns queue /operator/hrns-queue status
hrns queue /operator/hrns-queue result inventory
```

To cancel the job, use `hrns queue /operator/hrns-queue cancel inventory`. To attach a TUI to this parent, start it with the same workspace and configuration and add `--queue /operator/hrns-queue --no-queue-autostart`. Set `daemon_max_requests` and `daemon_max_tokens` in the parent configuration to limit requests and tokens across the queue. A value of zero leaves the corresponding queue-wide limit unset.

## Continue the same goal

`/queue --goal` is an experimental way to continue work across invocations. The parent resumes the same session, which can continue or wait within the remaining budget. Specify all five limits.

```text
/queue --goal --id review --requests 40 --tokens 100000 --iterations 5 --for 1d --slice 5m Check the documentation examples and report discrepancies with the implementation.
```

`--requests` caps total requests, `--tokens` sets a cumulative token threshold checked before each request, and `--iterations` caps the number of invocations. `--for` sets a deadline measured from submission and `--slice` limits each invocation. Waiting uses no model calls. The budget carries over on resumption, and the final response can take usage past the token threshold.

Use `/queue-note review MESSAGE` to add information to the same goal. Inspect delivery in `/job review`. A status of `claimed_completed` records the model's completion claim. Check the artifacts against your acceptance criteria.

The deadline must be within 30 days of submission and leave more than 30 seconds after any scheduled delay. Each invocation can last 31 to 3600 seconds. To send a note from the CLI, save an object such as `{"id":"documents-ready","text":"The requested documents are ready."}` in a file and use `hrns queue DIR note review FILE`. Resending the same ID and text adds it only once. Each note can contain up to 1024 bytes of text, with a limit of 64 notes per goal.

## Inspect interrupted jobs

The `owner_active` field in `status` tells you whether a parent owns the queue. If the owner disappears and the outcome cannot be established, the job stays `unknown`. Its external writes may already have happened, so hrns does not replay it automatically. Inspect the recorded result and the affected resource before submitting more work.
