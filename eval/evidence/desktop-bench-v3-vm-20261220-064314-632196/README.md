# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T21:45:50.101131+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ae9ddea3c01cd136ccf959a819e8921d3d2bfd45
Binary SHA-256 `29abc99862ed4647e1e7fc7601f38a2c0ad671ce3e381d1c094d6b8c594c923c`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 744.517 | 854.338 | 1096.012 | — | 3684.93 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 704.237 | 733.586 | 965.548 | — | 3127.82 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 641.371 | 656.018 | 811.412 | — | 1662.58 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 560.156 | 575.861 | 708.477 | — | 1500.363 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 722.145 | 751.978 | 990.902 | — | 5480.457 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 537.071 | 551.845 | 779.952 | — | 4191.521 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 498.768 | 509.923 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 485.56 | 495.198 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 778.437 | — | — | — | 5055.568 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 752.367 | — | — | — | 5065.339 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 70.778 | — |
| L6-2 | ja-JP | 67.286 | — |
| L6-5 | en-US | — | 240.677 |
| L6-5 | ja-JP | — | 220.525 |
