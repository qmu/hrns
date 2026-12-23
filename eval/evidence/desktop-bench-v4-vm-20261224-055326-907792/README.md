# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T20:53:56.341800+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1321.056 | 1583.835 | 1852.971 | — | 4385.628 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 579.382 | 644.047 | 917.913 | — | 3254.018 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 555.992 | 640.813 | 789.622 | — | 1665.158 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 534.434 | 552.996 | 711.343 | — | 1542.589 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 750.975 | 834.98 | 1083.174 | — | 5737.055 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 761.681 | 829.839 | 1065.256 | — | 4847.962 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 559.923 | 572.153 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 520.117 | 531.666 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 770.89 | — | — | — | 5018.068 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 727.076 | — | — | — | 5133.715 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 70.642 | — |
| L6-2 | ja-JP | 57.923 | — |
| L6-5 | en-US | — | 301.459 |
| L6-5 | ja-JP | — | 336.682 |
