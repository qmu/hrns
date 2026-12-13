# Run Lua workers in parallel

Full's `hrns fan` applies one Lua function to many inputs. Each node runs workers as coroutines and takes another job when a slot opens. When a worker needs a model, the parent sends the request and keeps the model credentials on its own machine.

## Try a local batch

Save this worker as `count.lua`. Its `run` function handles one input at a time. The parent checks each return value against `schema`. In Lua, `#` gives the length of a string in bytes.

```lua
return {
  schema = {
    type = "object", required = { "bytes" },
    properties = { bytes = { type = "integer" } }
  },
  run = function(job) return { bytes = #job.text } end
}
```

```sh
printf '%s\n' '{"text":"abc"}' '{"text":"東京"}' > jobs.jsonl
hrns fan --worker count.lua --jobs jobs.jsonl --nodes local:2 \
  --model fixture:0 --max-model-calls 0 --http none --out counts-1
cat counts-1/results.jsonl
```

Choose a new directory name for each run. This example disables model calls and HTTP requests. The two rows have `output.bytes` values of 3 and 6, in that order.

## Choose nodes and permissions

| Option | Purpose |
| --- | --- |
| `--nodes pi:4,local:2 --node-binary FILE` | Connect to the SSH host pi and copy a fan-enabled hrns binary built for that host. The numbers set worker slots per node. |
| `--model-parallel N`, `--max-model-calls N` | Limit simultaneous model calls and total model requests, respectively. |
| `--http any\|loopback\|none`, `--http-start-batch N` | Restrict HTTP destinations and stagger connection starts on each node. |
| `--deadline S`, `--retries N` | Set the deadline in seconds for the whole run and the number of retries per job. |
| `--root DIR`, `--allow-write` | Choose the file operation root and grant writes when needed. |
| `--allow-exec`, `--allow-agents` | Enable parent-side `proc.run` and `agent.run` separately. Use `--agent-parallel N` to limit concurrent Full children. |

Workers can use `http.get`, `model.complete` and `model.json`. Use `fan.map` to wait for additional jobs or `fan.spawn` to submit them and return immediately. Additional jobs count toward `--max-jobs`.

For live inference, set `--model` to a model available on the parent. To share the parent inference broker, pass its absolute socket path with `--broker-socket`. For a Chat Completions endpoint, set `HRNS_BASE_URL` and either `HRNS_API_KEY` or `HRNS_API_KEY_FILE` on the parent. The `--max-tokens` threshold is checked before another request starts. Responses to requests already in flight can take usage above it.

## Read results and resume a run

`results.jsonl` contains the outcomes in input order, including failures. Inspect `summary.json` for counts and usage, and `model-calls.jsonl` for individual model operations. If the worker defines `reduce`, its return value becomes `report.md`. A failed job or report generation error produces a nonzero exit code.

To resume an interrupted static batch, add `--resume` with the same inputs, worker, output directory, broker and child delegation settings. The parent keeps results already recorded in `settled.jsonl`. A job marked `effects_may_have_occurred` may already have written a file or started a process. Inspect the affected resource before submitting it again. Runs that added jobs dynamically cannot be resumed.
