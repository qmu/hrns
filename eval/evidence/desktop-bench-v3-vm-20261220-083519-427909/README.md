# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T23:38:01.588580+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fa2a2004aa164cc1d4a390c9f9cefc842999bd0
Binary SHA-256 `459b3f2e1021e7b2387035ee63497c355d0b765b65289030f62c6997901c7cab`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 767.774 | 880.4 | 1128.296 | — | 5056.213 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 739.148 | 754.11 | 986.983 | — | 3129.216 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 634.604 | 645.551 | 798.679 | — | 1626.095 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 571.968 | 589.328 | 729.34 | — | 1503.831 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 686.759 | 719.162 | 956.697 | — | 5516.345 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 1157.944 | 1174.342 | 1407.561 | — | 4934.998 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 458.959 | 469.887 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 461.705 | 471.826 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 857.985 | — | — | — | 5041.909 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 714.538 | — | — | — | 4978.874 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 81.213 | — |
| L6-2 | ja-JP | 66.767 | — |
| L6-5 | en-US | — | 282.365 |
| L6-5 | ja-JP | — | 321.57 |
