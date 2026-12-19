# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T22:39:51.249235+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9631631646fb8d51ae539f05794623c061e7c63c
Binary SHA-256 `219cf689e85eaba4f665b63762a93990f77e54495c01efb47f124c2b8fd0f9df`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 3501.851 | 3622.546 | 3853.879 | — | 6399.347 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 563.072 | 578.789 | 808.218 | — | 2989.8 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 654.698 | 685.653 | 831.056 | — | 1706.252 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 620.503 | 635.334 | 779.066 | — | 1594.749 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 562.032 | 576.924 | 808.411 | — | 4631.944 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 1072.181 | 1102.282 | 1329.295 | — | 5505.573 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 497.274 | 511.551 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 485.542 | 496.712 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 725.04 | — | — | — | 5134.924 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 742.015 | — | — | — | 4942.879 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 63.993 | — |
| L6-2 | ja-JP | 66.754 | — |
| L6-5 | en-US | — | 236.247 |
| L6-5 | ja-JP | — | 265.713 |
