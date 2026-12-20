# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T04:55:55.114092+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d098eeff92415228facad62244685c54a1a0f24f
Binary SHA-256 `debd063321790e3ababa0204fd40e6af868455fcf2426c2a26867404f9bae53e`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 3551.75 | 3657.876 | 3897.394 | — | 6176.548 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 739.613 | 769.287 | 995.351 | — | 3138.721 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 608.009 | 618.223 | 781.63 | — | 1696.052 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 701.362 | 716.714 | 879.06 | — | 1708.686 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 583.63 | 599.413 | 838.152 | — | 4686.608 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 1080.793 | 1107.472 | 1332.848 | — | 5116.356 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 507.451 | 519.807 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 454.208 | 465.467 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 739.056 | — | — | — | 5059.481 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 745.958 | — | — | — | 4918.018 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 56.017 | — |
| L6-2 | ja-JP | 74.849 | — |
| L6-5 | en-US | — | 338.498 |
| L6-5 | ja-JP | — | 252.809 |
