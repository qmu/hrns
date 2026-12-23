# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T03:30:12.055963+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 686.914 | 839.48 | 1064.355 | — | 3627.65 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 737.299 | 824.785 | 1058.454 | — | 3356.35 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 758.403 | 822.413 | 976.759 | — | 1858.79 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 678.212 | 696.02 | 889.496 | — | 1767.123 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 593.762 | 634.152 | 869.139 | — | 4712.4 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1053.498 | 1201.993 | 1437.325 | — | 5809.867 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 503.823 | 515.419 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 505.553 | 516.782 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 829.681 | — | — | — | 5229.356 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 783.178 | — | — | — | 5247.845 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 59.246 | — |
| L6-2 | ja-JP | 78.317 | — |
| L6-5 | en-US | — | 361.478 |
| L6-5 | ja-JP | — | 320.97 |
