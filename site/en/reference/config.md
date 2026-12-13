# Configuration

Pass a JSON object of up to 16 KiB with `--config FILE`. For example, save the following as `review.json` and run `hrns --config review.json --read-only -p "Explain how the tests are organized"`. This limits the number of model requests and the output of each response.

```json
{
  "max_requests": 20,
  "max_output_tokens": 2048,
  "model_options": { "reasoning_effort": "medium" }
}
```

Each field overrides the corresponding preset default. Unknown keys and out-of-range values cause a startup error. Explicit `--model`, `--effort` and `--base-url` options take precedence over the file.

## Default run budgets

| Field | Minimum | Standard | Full |
| --- | ---: | ---: | ---: |
| Model requests, `max_requests` | 40 | 200 | 1,000 |
| Loop turns, `max_turns` | 24 | 200 | 1,000 |
| Cumulative token threshold, `max_total_tokens` | 100,000 | 2,000,000 | 5,000,000 |
| Output tokens per response, `max_output_tokens` | 2,048 | 2,048 | 32,768 |
| Command attempts, `max_commands` | 128 | 200 | 1,000 |
| Seconds per command, `command_timeout_secs` | 60 | 60 | 900 |
| Model HTTP timeout in seconds, `http_timeout_secs` | 60 | 60 | 180 |
| Concurrent children, `max_subagents` | 4 | 4 | 16 |

These values depend on the preset. When a Full binary starts its automatic broker with the standard preset and no explicit configuration, it uses the Full values for the first four rows. hrns checks cumulative usage before the next request, so the final response can take the total past the threshold.

## Context and output size

`context_bytes` is the byte budget for conversation context. Minimum and Standard default to 48 KiB. Full starts at 48–512 KiB according to available memory. If you leave this field unset and the local model catalog lists an input window, Full can increase the budget up to 3 MiB, subject to available memory.

`tool_output_bytes` limits a single tool result. It defaults to 8 KiB in Minimum and Standard and 16–48 KiB in Full. An explicit value must be at least 256 bytes and at most half of `context_bytes`. The default `file_bytes` limit is 1 MiB.

Ordinary Standard and Full parent sessions enable `recoverable_compaction` by default. Messages removed during compaction are saved with the session so you can retrieve the original text. Both `automatic_native_compaction` and `memory_decay` require `recoverable_compaction`.

## Connections, permissions and records

| Field | Use |
| --- | --- |
| `model`, `base_url`, `model_options` | Select the model, compatible API endpoint and provider options. [Connecting a model](/guide/models) |
| `broker_socket`, `broker_stdio` | Request inference through a parent over a socket or standard I/O. |
| `executor_socket`, `environment_command` | Select a command executor socket or supply the argument vector for an environment that also handles file access. |
| `exec_network` | Defaults to `"none"`. On macOS, select `"loopback"` to reach local services from confined commands. [Security](/guide/security) |
| `policy` | Select `"ask_when_needed"` to enable the bundled confirmation policy. [Selective confirmation](/extend/ask-when-needed) |
| `metrics_file`, `otel_endpoint` | Configure per-call records and an OTLP/HTTP export destination. [Metrics and OpenTelemetry](/ops/observability) |
| `daemon_max_requests`, `daemon_max_tokens` | Set queue-wide limits for the daemon. Zero leaves that queue-wide limit unset. |
| `docker`, `ssh`, `secret_broker` | Configure Full deployment targets and the policy for credentialed actions performed by the parent. [Pipelines and deployment](/ops/pipelines) |

## Assign models to roles

Full's `orchestrate` extension can use different models for design, implementation and verification. Save this example as `roles.json` to use Gemini for design and the local Codex CLI for implementation and read-only review. Select the moderator with `--model` at startup. See the [terminal UI guide](/guide/tui) for authentication and startup commands.

```json
{
  "designer_model": "gemini-4-carbon",
  "implementer_model": "gpt-6.2-sol",
  "implementer_effort": "low",
  "verifier_harness": "codex",
  "verifier_model": "gpt-6.2-astra"
}
```

Use `designer_max_requests` to cap design requests and `implementer_timeout_secs` and `verifier_timeout_secs` to limit how long each role can run. The defaults are 8 requests, 1,800 seconds and 900 seconds respectively.

### Build a team

List up to eight `plan`, `review` and `implement` members in `team` to run them at once with `/team`. Each member takes `name`, `role`, `harness` (`gemini`, `claude`, `codex` or `antigravity`), `model`, `effort`, `service_tier` (`fast`, `flex` or `priority`) and `timeout_secs` (30 to 3,600, default 1,800). Without `team`, the team is a Gemini Carbon planner, a Fable reviewer and a Sol 6.2 low fast implementer. Only `codex` and `antigravity` members can edit, and a `gemini` member uses the same model as `designer_model`. See the [terminal UI guide](/guide/tui) for usage.
