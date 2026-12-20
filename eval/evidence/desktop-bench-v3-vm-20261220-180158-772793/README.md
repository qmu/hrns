# hrns desktop text v3 · background · live · vm · 2026-12-20T09:04:50.447612+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3bad681b039b8aea1dab5e31dbef8dabc56457d5
Binary SHA-256 `17fdab3030d9ded8b14cb21468bea1fa93d84217ce8c5fc5f8b1782d19daf288`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | — | — | — | — | 1006.145 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 854.459 | 1715.058 | 2125.698 | — | 12852.102 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 4814.397 | 7088.018 | 7216.133 | — | 11124.106 | 2 | 3 | 0 | fail |
| L4-2 | ja-JP | — | 4700.345 | 8786.528 | 8929.367 | — | 79731.055 | 7 | 13 | 0 | fail |
| L4-3 | en-US | — | 747.469 | 1471.902 | — | — | 2782.946 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 633.357 | 1357.564 | 2437.201 | — | 3485.625 | 4 | 0 | 0 | pass |
| L4-4 | en-US | — | 1696.474 | 6249.289 | 6475.802 | — | 17932.697 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 2546.548 | 8469.235 | 8693.066 | — | 19785.089 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 2049.346 | 2069.8 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | — | 8355.574 | 0 | 1 | 0 | fail |

- actor_failed

- decision_failed

- invalid_actor_command

- unsupported_background
