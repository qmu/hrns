# Benchmarks

## Coding and operational tasks

The November 24, 2026 comparison scheduled three repetitions per product. Each repetition included eight coding tasks, four operational tasks and one separate parallel-command task. hrns, Pi, OpenCode and Codex used GPT-6.1-sol. Claude Code used Sonnet 5.5. The table gives medians over complete repetitions. Codex reached the token stop in two repetitions, so its figures come from one.

| Product | Coding tasks passed (of 8) | Operations passed (of 4) | Fresh tokens | Parallel task (seconds) |
| --- | ---: | ---: | ---: | ---: |
| hrns | 8 | 4 | 61,650 | 28.5 |
| Pi | 8 | 4 | 77,583 | 28.6 |
| OpenCode | 8 | 3 | 206,146 | 29.0 |
| Codex | 8 | 4 | 165,871 | 31.2 |
| Claude Code | 6 | 3 | 146,427 | 26.6 |

Fresh tokens count uncached input plus output across the first twelve tasks. The last column measures a separate task that asks for the results of four independent 20-second commands. hrns ran with the core profile and full access. [Per-task observations and scorecard](https://github.com/qmu/hrns/blob/94cc72ca05c1227f75881b1d070aea9bbeb243aa/docs/reports/weekly/scorecard-v22-reps-20261124/scorecard.json)

## Working with five children

A separate November 7, 2026 comparison gave each parent five independent directories to work in using Sonnet 5.5. On the short tasks, hrns passed 80 of 80 across 16 runs and Claude Code passed 70 of 70 across 14 runs. Median times per five-task run were 38.0 and 38.3 seconds respectively.

hrns used the Anthropic API directly and peaked at 82–233 MiB across the process tree. In a separate measurement using the `claude` command, the parent and five child conversations each needed an external process, bringing the peak to 1.96–1.98 GiB. Factor the connection type into your choice of concurrency. [Benchmark conditions and task definitions](https://github.com/qmu/hrns/blob/94cc72ca05c1227f75881b1d070aea9bbeb243aa/docs/subagent-benchmark.md)

## Comparing with your environment

Check the acceptance conditions, model, reasoning effort, permissions, connection type and repetition count. Measure the installed executable size separately from runtime memory across the parent, children and external commands. For measurements you can collect on your own runs, see [metrics and OpenTelemetry](/ops/observability).
