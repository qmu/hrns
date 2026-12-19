# hrns desktop text v3 · background · offline · vm · 2026-12-19T21:53:16.289119+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ae9ddea3c01cd136ccf959a819e8921d3d2bfd45
Binary SHA-256 `29abc99862ed4647e1e7fc7601f38a2c0ad671ce3e381d1c094d6b8c594c923c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1069.656 | 1070.162 | 1518.536 | — | 3063.348 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 549.403 | 559.402 | 984.066 | — | 2384.065 | 5 | 0 | 4 | fail |
| L4-2 | en-US | — | 611.293 | 621.789 | 746.46 | — | 4889.498 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 468.263 | 478.263 | 616.535 | — | 4372.595 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 1137.3 | 1148.88 | 1378.243 | — | 2267.446 | 3 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 1043.066 | 1053.199 | 1281.632 | — | 1939.847 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 440.434 | 451.238 | 677.762 | — | 3347.695 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 438.033 | 448.854 | 688.786 | — | 3357.606 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 420.796 | 435.944 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 408.414 | 419.286 | 0 | 1 | 0 | pass |

- unsupported_background
