# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T03:03:51.309746+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 47ec318f8d8060cf1f91943be804b672cc995743
Binary SHA-256 `4347a33a6b64c2f7ae5ea6a2b655ea9e205dbd6cf947a755040a69f884ec5e8d`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 2160.086 | 2260.817 | 2495.193 | — | 4920.709 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 565.803 | 582.131 | 822.214 | — | 2976.931 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 642.676 | 656.784 | 820.305 | — | 1777.817 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 577.852 | 591.858 | 733.463 | — | 1552.457 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 760.448 | 788.344 | 1028.476 | — | 5700.688 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 494.325 | 519.934 | 750.634 | — | 4233.681 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 436.977 | 447.845 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 458.864 | 472.192 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 721.243 | — | — | — | 4943.709 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 756.619 | — | — | — | 5063.55 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 141.654 | — |
| L6-2 | ja-JP | 69.011 | — |
| L6-5 | en-US | — | 272.754 |
| L6-5 | ja-JP | — | 246.84 |
