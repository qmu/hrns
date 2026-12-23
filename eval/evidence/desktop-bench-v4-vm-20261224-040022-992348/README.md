# hrns desktop text v4 · background · live · vm · 2026-12-23T19:00:53.148450+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3236.708 | 7368.731 | 7762.838 | — | 27177.889 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2805.72 | 5295.803 | 5690.42 | — | 30723.897 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 8094.096 | 8404.546 | 8549.209 | — | 26394.164 | 4 | 2 | 3 | pass | True | False |
| L4-2 | ja-JP | — | 4057.953 | 4362.76 | 4504.136 | — | 55828.43 | 7 | 2 | 4 | fail | True | False |
| L4-3 | en-US | — | 1742.046 | 3614.734 | 3879.4 | — | 54822.85 | 7 | 3 | 4 | fail | False | False |
| L4-3 | ja-JP | — | 2475.692 | 4366.397 | 4629.356 | — | 31372.127 | 4 | 1 | 2 | pass | True | False |
| L4-4 | en-US | — | 2407.5 | 6271.962 | 6508.368 | — | 31719.796 | 6 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 2587.98 | 10880.581 | 11134.643 | — | 28909.289 | 3 | 2 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 1537.188 | 1550.954 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3194.379 | 3205.52 | 0 | 2 | 0 | fail | False | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- decision_failed

- duplicate_acknowledgement

- native state or operation mismatch
