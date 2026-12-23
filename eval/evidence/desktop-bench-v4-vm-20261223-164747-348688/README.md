# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T07:48:18.939571+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 564af4188cb1c7bb6e13a915225f80fcf598f80d
Binary SHA-256 `09123df292f08a8a563d27ebacfa6211ad5b906cdf9255b236a040c93ede9cca`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 744.766 | 869.343 | 1101.518 | — | 3394.065 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 1060.577 | 1104.34 | 1347.688 | — | 3801.921 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 607.627 | 627.226 | 822.199 | — | 1705.204 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 705.755 | 725.688 | 880.689 | — | 1766.184 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 737.962 | 832.205 | 1060.748 | — | 5890.72 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 634.822 | 696.073 | 948.155 | — | 4803.869 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 542.908 | 556.41 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 489.819 | 502.118 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1004.085 | — | — | — | 5471.03 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 723.891 | — | — | — | 5158.499 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 61.364 | — |
| L6-2 | ja-JP | 76.56 | — |
| L6-5 | en-US | — | 358.034 |
| L6-5 | ja-JP | — | 354.835 |
