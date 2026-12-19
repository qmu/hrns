# hrns desktop text v3 · background · offline · vm · 2026-12-19T21:49:07.098114+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ae9ddea3c01cd136ccf959a819e8921d3d2bfd45
Binary SHA-256 `29abc99862ed4647e1e7fc7601f38a2c0ad671ce3e381d1c094d6b8c594c923c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 900.399 | 911.947 | 1068.552 | — | 11086.822 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1512.415 | 1512.984 | 1661.965 | — | 11110.711 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1148.302 | 1150.391 | 1292.731 | — | 4326.388 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1205.834 | 1207.924 | 1346.397 | — | 4488.524 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 658.849 | 664.528 | 803.085 | — | 4736.552 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 577.54 | 582.913 | 712.835 | — | 4242.926 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 441.513 | 450.938 | 593.947 | — | 6961.044 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 523.767 | 524.308 | 672.319 | — | 6060.538 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 712.705 | 718.442 | 849.807 | — | 2724.318 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 708.959 | 709.488 | 841.01 | — | 2750.917 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
