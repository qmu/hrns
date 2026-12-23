# hrns desktop text v4 · background · offline · vm · 2026-12-23T18:33:47.808161+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1477.475 | 1478.088 | 1650.209 | — | 12625.536 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 888.832 | 899.149 | 1114.661 | — | 10419.141 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1430.507 | 1433.072 | 1602.431 | — | 4931.235 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1293.5 | 1295.768 | 1487.425 | — | 4712.492 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 696.44 | 696.971 | 869.203 | — | 4843.499 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 661.739 | 668.931 | 794.953 | — | 4699.06 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 516.961 | 552.38 | 690.351 | — | 7236.088 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 485.712 | 521.415 | 666.521 | — | 6483.537 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 915.031 | 923.738 | 1061.109 | — | 2627.877 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 837.363 | 846.706 | 985.683 | — | 2585.729 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
