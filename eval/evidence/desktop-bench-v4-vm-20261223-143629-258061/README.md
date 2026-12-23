# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T05:37:03.296158+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 951.337 | 1102.099 | 1366.707 | — | 4058.032 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 782.247 | 868.7 | 1153.916 | — | 3559.511 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 667.243 | 685.098 | 873.667 | — | 1817.041 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 729.116 | 756.495 | 921.46 | — | 1900.719 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 908.813 | 1050.119 | 1323.331 | — | 6409.853 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 572.65 | 632.874 | 890.272 | — | 4744.791 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 551.47 | 562.287 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 608.742 | 619.26 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 982.66 | — | — | — | 5522.042 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 937.383 | — | — | — | 5234.321 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 75.493 | — |
| L6-2 | ja-JP | 104.121 | — |
| L6-5 | en-US | — | 482.06 |
| L6-5 | ja-JP | — | 361.082 |
