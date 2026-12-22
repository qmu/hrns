# hrns desktop text v4 · background + guide · offline · vm · 2026-12-22T16:40:35.918378+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9f075eda685acb6a3706ddca5d8955e738f6a22e
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1034.771 | 1185.25 | 1418.501 | — | 4859.4 | 5 | 0 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 761.721 | 787.618 | 1082.789 | — | 3721.374 | 5 | 0 | 2 | pass | True | False |
| L6-2 (background) | en-US | — | 677.496 | 695.39 | 872.09 | — | 1772.841 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 624.08 | 640.07 | 792.496 | — | 1658.224 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 580.572 | 594.9 | 833.77 | — | 4409.128 | 7 | 0 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 550.479 | 571.121 | 804.102 | — | 4990.727 | 7 | 0 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 965.508 | 1018.07 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 1281.679 | 1309.883 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1103.761 | — | — | — | 5543.155 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 931.173 | — | — | — | 5356.759 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 72.798 | — |
| L6-2 | ja-JP | 77.667 | — |
| L6-5 | en-US | — | 347.822 |
| L6-5 | ja-JP | — | 316.69 |
