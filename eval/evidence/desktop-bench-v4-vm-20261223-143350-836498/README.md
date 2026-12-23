# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T05:34:21.919005+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 989.894 | 1115.308 | 1365.957 | — | 4332.886 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 575.295 | 651.078 | 889.886 | — | 3258.386 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 747.964 | 768.636 | 982.667 | — | 1868.032 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 675.424 | 694.178 | 900.488 | — | 1757.561 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 603.473 | 690.617 | 930.618 | — | 5147.573 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1016.636 | 1179.526 | 1411.385 | — | 5802.992 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 612.153 | 631.352 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 878.738 | 902.918 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1261.055 | — | — | — | 5712.514 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 868.147 | — | — | — | 5110.036 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 66.391 | — |
| L6-2 | ja-JP | 63.508 | — |
| L6-5 | en-US | — | 325.881 |
| L6-5 | ja-JP | — | 303.846 |
