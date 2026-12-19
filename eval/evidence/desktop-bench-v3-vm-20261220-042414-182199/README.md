# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T19:26:58.922703+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a7ffc9c32ef0731d4040d9d98caff6bfc610430b
Binary SHA-256 `00bf245836c5d4d742c00811470c077f5f6c04574cd92887698e948fd1ba24b3`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 740.533 | 839.098 | 1145.338 | — | 1996.088 | 4 | 0 | 2 | fail (overlay_draw_timeout) |
| L6-1 (background) | ja-JP | — | 667.366 | 682.394 | 909.729 | — | 3262.598 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 629.176 | 642.58 | 787.955 | — | 2082.69 | 3 | 0 | 0 | fail (abort_deadline_missed) |
| L6-2 (background) | ja-JP | — | 759.718 | 789.561 | 951.299 | — | 2515.286 | 3 | 0 | 0 | fail (abort_deadline_missed) |
| L6-3 (background) | en-US | — | 1048.74 | 1080.874 | 1311.455 | — | 5274.385 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 537.782 | 551.608 | 782.949 | — | 4261.97 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 456.33 | 469.162 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 462.283 | 474.497 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | — | — | — | — | 5099.317 | 1 | 0 | 0 | fail (guide_overlay_unobserved) |
| L6-5 (guide) | ja-JP | — | — | — | — | — | 5439.944 | 1 | 0 | 0 | fail (coexistence_violation) |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 547.022 | — |
| L6-2 | ja-JP | 776.186 | — |
| L6-5 | en-US | — | — |
| L6-5 | ja-JP | — | — |

- abort_deadline_missed

- coexistence_violation

- guide_overlay_unobserved

- overlay_draw_timeout
