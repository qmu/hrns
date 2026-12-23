# hrns desktop text v4 · background · offline · vm · 2026-12-23T18:40:49.799963+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1347.787 | 1791.009 | 1948.493 | — | 13298.85 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 724.647 | 1162.437 | 1317.86 | — | 12748.297 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 633.223 | 1000.333 | 1138.585 | — | 2855.453 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 482.012 | 859.45 | 1002.476 | — | 2728.158 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 784.803 | 796.326 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 738.592 | 749.676 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1396.596 | 1414.159 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1012.675 | 1029.596 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 726.749 | 1017.948 | 1157.043 | — | 4024.981 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 537.588 | 819.348 | 957.596 | — | 3733.808 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 513.987 | — | — | — | 526.365 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 484.919 | — | — | — | 497.183 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
