# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T05:00:19.898246+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 728.263 | 852.766 | 1094.437 | — | 3516.261 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 925.389 | 1026.265 | 1256.307 | — | 3620.648 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 701.161 | 810.535 | 983.087 | — | 2048.531 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 1115.652 | 1143.265 | 1298.324 | — | 2501.243 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 630.114 | 689.27 | 938.298 | — | 2796.115 | 3 | 2 | 0 | fail (unsupported_background) | False | False |
| L6-3 (background) | ja-JP | — | 1401.587 | 1550.077 | 1784.58 | — | 6257.381 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 507.5 | 519.082 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 548.406 | 558.781 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 881.409 | — | — | — | 5241.709 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 840.241 | — | — | — | 4981.293 | 3 | 0 | 2 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 99.28 | — |
| L6-2 | ja-JP | 91.313 | — |
| L6-5 | en-US | — | 317.522 |
| L6-5 | ja-JP | — | 236.258 |

- unsupported_background
