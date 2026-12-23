# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T14:10:09.204431+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 2870.998 | 3059.354 | 3302.305 | — | 5720.304 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 563.736 | 634.813 | 870.419 | — | 3128.825 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 597.962 | 617.822 | 782.768 | — | 1616.697 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 561.832 | 580.764 | 722.314 | — | 1585.738 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 537.678 | 580.481 | 819.426 | — | 4434.953 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 533.487 | 582.329 | 815.602 | — | 5027.089 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 964.32 | 1049.861 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 464.434 | 475.027 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 825.702 | — | — | — | 5139.617 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 645.743 | — | — | — | 4929.051 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 77.821 | — |
| L6-2 | ja-JP | 55.169 | — |
| L6-5 | en-US | — | 339.0 |
| L6-5 | ja-JP | — | 289.081 |
