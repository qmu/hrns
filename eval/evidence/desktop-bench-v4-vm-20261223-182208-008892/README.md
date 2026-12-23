# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T09:22:37.822459+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 857.672 | 982.074 | 1255.103 | — | 3635.959 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 519.72 | 569.298 | 806.47 | — | 3134.342 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 688.76 | 751.39 | 919.191 | — | 1773.551 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 552.71 | 570.894 | 716.468 | — | 1563.032 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 591.982 | 679.359 | 913.097 | — | 5152.611 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1281.037 | 1424.535 | 1657.21 | — | 5279.489 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 598.304 | 609.604 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 505.737 | 519.851 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 767.964 | — | — | — | 5194.696 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 710.861 | — | — | — | 5080.112 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 71.013 | — |
| L6-2 | ja-JP | 76.459 | — |
| L6-5 | en-US | — | 365.564 |
| L6-5 | ja-JP | — | 350.052 |
