# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T20:04:31.193049+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d1293f00715b42c2fe03a0a3c1aee8bc5c0f8733
Binary SHA-256 `789ec12a59ee0cf1407e09c29752a8c615ed99c200aba126fa9414f4aaaec863`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 4074.881 | 4166.512 | 4446.795 | — | 5456.721 | 4 | 0 | 2 | fail (overlay_draw_timeout) |
| L6-1 (background) | ja-JP | — | 647.575 | 661.492 | 901.031 | — | 3068.342 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 631.77 | 646.432 | 796.811 | — | 1658.869 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 566.456 | 579.273 | 718.758 | — | 1557.935 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 709.639 | 728.002 | 979.73 | — | 5634.358 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 584.616 | 596.461 | 833.529 | — | 4262.045 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 462.08 | 471.712 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 466.919 | 477.89 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 805.963 | — | — | — | 5048.075 | 3 | 0 | 0 | fail (guide) |
| L6-5 (guide) | ja-JP | — | 782.627 | — | — | — | 5147.587 | 3 | 0 | 0 | fail (guide) |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 66.639 | — |
| L6-2 | ja-JP | 69.345 | — |
| L6-5 | en-US | — | 296.921 |
| L6-5 | ja-JP | — | 367.841 |

- guide

- overlay_draw_timeout
