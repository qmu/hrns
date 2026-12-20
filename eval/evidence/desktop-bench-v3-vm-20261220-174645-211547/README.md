# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T08:49:42.629625+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision da25e13da5aa41bdbbbb73831021ff686bbfaf76
Binary SHA-256 `4d6e3c72589dd46aac5bddfb8e2db8126ca9b10bb912ae5de1d31c0d0e1d8e1e`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 1189.246 | 1316.741 | 1560.312 | — | 5808.651 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 590.011 | 604.277 | 843.378 | — | 3171.098 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 677.319 | 692.374 | 844.126 | — | 1714.75 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 694.449 | 759.338 | 907.641 | — | 1920.333 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 1351.708 | 1393.389 | 1629.949 | — | 6589.634 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 665.597 | 681.572 | 930.364 | — | 4912.675 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 694.851 | 709.545 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 654.603 | 667.993 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 887.63 | — | — | — | 5147.534 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 714.826 | — | — | — | 4956.165 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 75.675 | — |
| L6-2 | ja-JP | 123.606 | — |
| L6-5 | en-US | — | 237.781 |
| L6-5 | ja-JP | — | 293.344 |
