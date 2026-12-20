# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T03:54:23.600313+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 491f28c177291b188fbc67555dee55a486aa0962
Binary SHA-256 `0dec2799657ded4d2fb371f526057069ce5c0c698ef0d7b22e09d87ca4be6732`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 854.372 | 960.15 | 1208.875 | — | 6601.855 | 7 | 0 | 4 | pass |
| L6-1 (background) | ja-JP | — | 568.136 | 583.431 | 810.918 | — | 2980.252 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 733.765 | 748.427 | 895.155 | — | 1727.365 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 644.362 | 672.276 | 817.019 | — | 1635.046 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 1185.944 | 1218.575 | 1454.295 | — | 5984.156 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 479.167 | 492.217 | 723.626 | — | 4116.297 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 472.181 | 483.216 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 448.805 | 459.391 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 724.534 | — | — | — | 5095.365 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 758.843 | — | — | — | 5048.269 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 84.786 | — |
| L6-2 | ja-JP | 103.479 | — |
| L6-5 | en-US | — | 306.549 |
| L6-5 | ja-JP | — | 291.053 |
