# hrns desktop text v3 · background + guide · offline · vm · 2026-12-19T20:49:51.723471+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6dafcd40e0a27c8d3c992c1d1d38e3b4ff956ab5
Binary SHA-256 `0af01dac1d990b5fadb35f95433d3aaced7e1885aca5948f565e985cd604c08d`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 705.479 | 800.592 | 1094.071 | — | 4046.265 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 568.8 | 580.003 | 812.215 | — | 3084.403 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 705.268 | 720.958 | 867.178 | — | 1708.289 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 690.293 | 727.969 | 880.477 | — | 1691.842 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 1269.528 | 1300.381 | 1527.259 | — | 6048.732 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 539.078 | 555.355 | 796.249 | — | 4196.975 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 468.891 | 482.85 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 455.367 | 466.601 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 787.557 | — | — | — | 5162.142 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 748.856 | — | — | — | 5023.262 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 71.194 | — |
| L6-2 | ja-JP | 58.471 | — |
| L6-5 | en-US | — | 273.359 |
| L6-5 | ja-JP | — | 252.342 |
