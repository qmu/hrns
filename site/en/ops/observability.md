# Metrics and OpenTelemetry

To inspect how long a model took to respond or how many tokens it used, read `.hrns/metrics.jsonl` in the workspace. The Rust host appends one row per observed model call. No Lua plugin is required.

## Read local measurements

After running a task that uses a model, inspect the file in that workspace. If you have `jq`, you can select the fields to display.

```sh
tail -n 5 .hrns/metrics.jsonl | jq '{session, model, input_tokens, output_tokens, total_ms, output_tps, tps_basis, failed}'
```

| Fields | Interpretation |
| --- | --- |
| `session`, `provider`, `model` | Session, provider route and requested model. |
| `input_tokens`, `cached_tokens`, `cache_write_tokens` | The input total includes cached input. The latter two fields give cache reads and writes. |
| `output_tokens`, `reasoning_tokens` | Output and reasoning token counts reported by the provider. |
| `headers_ms`, `first_token_ms`, `total_ms` | Elapsed time to response headers, first token and response completion. |
| `wall_ms`, `failed` | Elapsed time measured by the host and whether the request failed. |

Unreported values are omitted. The `jq` command above displays them as `null`. Child workers do not append to this file. When the file would exceed 4 MiB, hrns drops older rows and keeps roughly the newest half. Set `"metrics_file": false` in the configuration to disable the local metrics file.

Conversation events from `--json` include the latest call in `telemetry` and cumulative values in `telemetry_total`. Each cumulative `*_reported` field counts the requests that supplied that measurement. If only some requests reported it, the total covers only those requests.

## Compare throughput

`output_tps` divides output tokens by `generation_ms` and converts the rate to tokens per second. It is recorded when both the output count and the measurement interval are positive.

- `after_first_token` measures from the first token to the end of the response.
- `whole_request` uses the full request duration, including the wait for the first token.

Compare measurements with the same `tps_basis`. The session rate uses the sum of output tokens divided by the sum of generation times for calls with a measurable rate.

## Export to a collector

Builds with the HTTP feature, including the usual Standard and Full builds, can export model and tool calls as traces, and model duration and token usage as metrics. Export is disabled by default. Start a collector that accepts OTLP/HTTP JSON, then run hrns with its endpoint.

```sh
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 \
  OTEL_SERVICE_NAME=hrns-local hrns -p "Summarize README.md."
```

hrns appends `/v1/traces` and `/v1/metrics` to the base URL. To route each signal separately, use complete URLs in `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` and `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`. The supported format is `http/json`. Set `OTEL_SDK_DISABLED=true` to turn off export. Traces omit prompt text and tool arguments.
