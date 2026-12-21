# hrns desktop text v3 · background · live · vm · 2026-12-21T18:34:01.637229+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ebfea7542bded9144a382d5469a0f54c69ad1a6b
Binary SHA-256 `71e1dc8a0ecdcecc8f9e304d19510358e33fdfae6de92e5c4865b94e1b320e48`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2141.444 | 3263.969 | 3666.113 | — | 7972.502 | 3 | 1 | 0 | fail |
| L4-1 | ja-JP | — | 1245.119 | 1904.411 | 2322.298 | — | 11215.507 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 3573.822 | 5912.527 | 6079.545 | — | 21433.558 | 4 | 5 | 0 | fail |
| L4-2 | ja-JP | — | 2609.049 | 4890.399 | 5019.362 | — | 19769.083 | 6 | 7 | 0 | pass |
| L4-3 | en-US | — | 917.481 | 1635.087 | 1882.728 | — | 2640.86 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 970.855 | 1687.047 | 1943.662 | — | 2851.237 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1877.527 | 5969.092 | 6215.078 | — | 13023.347 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 1817.949 | 6538.157 | 6778.429 | — | 13764.762 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 1936.494 | 1953.977 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2440.164 | 2461.868 | 0 | 1 | 0 | pass |

- actor_unavailable

- native state or operation mismatch

- overlay_draw_timeout
