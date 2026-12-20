# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T01:13:45.352635+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4f9e044fd2450562b30f01b0c45822eefb0aadd7
Binary SHA-256 `0b7e1af7add09bb594a04800166963560f887c6527b9e27d368e2b7e69c5a88f`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 3875.09 | 3995.078 | 4245.047 | — | 6642.289 | 7 | 0 | 4 | pass |
| L6-1 (background) | ja-JP | — | 571.824 | 586.947 | 830.88 | — | 2998.889 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 766.239 | 797.574 | 948.775 | — | 1849.77 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 580.532 | 593.67 | 733.041 | — | 1569.871 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 568.625 | 584.477 | 820.468 | — | 4550.659 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 1070.818 | 1105.292 | 1332.675 | — | 5633.246 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 449.372 | 462.956 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 506.277 | 517.38 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 752.869 | — | — | — | 5143.676 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 714.089 | — | — | — | 5002.853 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 56.52 | — |
| L6-2 | ja-JP | 85.253 | — |
| L6-5 | en-US | — | 338.006 |
| L6-5 | ja-JP | — | 283.522 |
