# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T18:39:32.275851+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 4045.7 | 4168.405 | 4411.376 | — | 6754.946 | 6 | 3 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 857.185 | 953.136 | 1210.449 | — | 3456.658 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 603.509 | 619.904 | 787.754 | — | 1707.863 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 741.824 | 764.617 | 924.291 | — | 2246.536 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1323.576 | 1487.336 | 1715.075 | — | 5504.778 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 580.055 | 664.927 | 906.108 | — | 4577.862 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 583.561 | 594.942 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 452.477 | 462.629 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 817.459 | — | — | — | 5335.439 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 778.752 | — | — | — | 5053.688 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 116.182 | — |
| L6-2 | ja-JP | 251.76 | — |
| L6-5 | en-US | — | 345.179 |
| L6-5 | ja-JP | — | 269.012 |
