# hrns desktop text v3 · background + guide · offline · vm · 2026-12-20T05:47:43.911353+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6b4f031d5daa5c990ef2a1a31e7a2f683b38ffcd
Binary SHA-256 `4415f2c6138007ce906f76a55206dd3d47a596c9ab665879cdaf9bdb131fc235`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L6-1 (background) | en-US | — | 1404.913 | 1510.942 | 1742.272 | — | 4010.763 | 7 | 0 | 6 | pass |
| L6-1 (background) | ja-JP | — | 591.537 | 605.477 | 839.822 | — | 3129.673 | 7 | 0 | 6 | pass |
| L6-2 (background) | en-US | — | 798.676 | 812.203 | 967.303 | — | 1844.569 | 3 | 0 | 0 | pass |
| L6-2 (background) | ja-JP | — | 564.724 | 579.087 | 723.153 | — | 1483.514 | 3 | 0 | 0 | pass |
| L6-3 (background) | en-US | — | 575.395 | 603.307 | 831.089 | — | 4704.946 | 9 | 0 | 6 | pass |
| L6-3 (background) | ja-JP | — | 1017.077 | 1051.988 | 1277.885 | — | 5244.78 | 9 | 0 | 6 | pass |
| L6-4 (background) | en-US | — | — | — | — | 526.836 | 539.786 | 0 | 1 | 0 | pass |
| L6-4 (background) | ja-JP | — | — | — | — | 509.578 | 520.209 | 0 | 1 | 0 | pass |
| L6-5 (guide) | en-US | — | 739.729 | — | — | — | 5092.236 | 3 | 0 | 0 | pass |
| L6-5 (guide) | ja-JP | — | 737.285 | — | — | — | 4980.611 | 3 | 0 | 0 | pass |

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 52.252 | — |
| L6-2 | ja-JP | 53.681 | — |
| L6-5 | en-US | — | 275.439 |
| L6-5 | ja-JP | — | 248.614 |
