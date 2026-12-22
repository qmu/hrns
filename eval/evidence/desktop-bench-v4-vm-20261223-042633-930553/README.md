# hrns desktop text v4 · background + guide · offline · vm · 2026-12-22T19:27:24.659854+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1439.933 | 1593.186 | 1852.765 | — | 4568.398 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 739.853 | 873.028 | 1107.793 | — | 3612.572 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 796.585 | 955.082 | 1108.841 | — | 2121.301 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 714.827 | 741.525 | 900.317 | — | 1954.666 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 734.129 | 849.211 | 1079.045 | — | 6243.306 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1578.018 | 1791.43 | 2087.07 | — | 6677.156 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 673.877 | 688.059 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 645.291 | 661.089 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 891.918 | — | — | — | 5354.648 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 855.752 | — | — | — | 5400.833 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 116.62 | — |
| L6-2 | ja-JP | 162.141 | — |
| L6-5 | en-US | — | 322.588 |
| L6-5 | ja-JP | — | 451.604 |
