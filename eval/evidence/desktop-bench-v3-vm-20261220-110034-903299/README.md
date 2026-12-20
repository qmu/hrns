# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T02:03:11.900296+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fceb26dc2f93e6dbede031160f50d348a704de6
Binary SHA-256 `b765213522e74a8e8a6d83da1fcf0f23a095fd3aa36e9425ff506a6365e1be2c`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 899.54 | 1012.525 | 1251.047 | — | 4263.884 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 582.14 | 594.255 | 833.771 | — | 3172.847 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 574.179 | 590.069 | 729.931 | — | 1553.364 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 593.9 | 609.325 | 749.876 | — | 1599.186 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 548.208 | 563.139 | 794.286 | — | 4306.761 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 807.098 | 834.486 | 1062.894 | — | 5538.546 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 481.173 | 492.895 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 503.092 | 514.645 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 730.51 | — | — | — | 5087.564 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 710.881 | — | — | — | 5136.738 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 67.251 | — |
| L6-2 | ja-JP | 67.142 | — |
| L6-5 | en-US | — | 293.392 |
| L6-5 | ja-JP | — | 299.905 |
