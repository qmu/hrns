# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T00:25:35.000257+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bd19dc03f08ee56bda8af0d351caf218ace64b4
Binary SHA-256 `530c179cdeba878df7e20ca22d540778ae0af83bd1d943f29f2533ca2f543cc1`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 769.398 | 866.765 | 1123.476 | — | 3474.256 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 532.182 | 563.505 | 798.792 | — | 3025.01 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 647.292 | 679.39 | 832.576 | — | 1695.656 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 692.009 | 728.388 | 888.43 | — | 1827.983 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 1355.772 | 1383.803 | 1620.009 | — | 5853.734 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 566.676 | 580.897 | 804.682 | — | 4231.437 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 498.774 | 513.357 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 492.234 | 502.291 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 753.0 | — | — | — | 5200.787 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 758.071 | — | — | — | 5126.105 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 60.75 | — |
| L6-2 | ja-JP | 142.24 | — |
| L6-5 | en-US | — | 387.34 |
| L6-5 | ja-JP | — | 302.25 |
