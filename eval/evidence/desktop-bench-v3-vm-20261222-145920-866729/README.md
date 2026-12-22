# hrns desktop text v3 · background · live · vm · 2026-12-22T05:59:52.234122+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1574.759 | 2231.654 | 2628.833 | — | 10720.291 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1029.64 | 1679.994 | 2078.788 | — | 10899.272 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 3218.28 | 5513.554 | 5645.979 | — | 20645.194 | 6 | 7 | 0 | pass |
| L4-2 | ja-JP | — | 2222.047 | 4614.949 | 4749.216 | — | 19917.82 | 6 | 7 | 0 | pass |
| L4-3 | en-US | — | 954.603 | 1670.199 | 1940.254 | — | 2800.658 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 1019.334 | 1734.488 | 2000.917 | — | 2826.086 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 2231.614 | 6192.698 | 6424.217 | — | 13190.467 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 2250.793 | 6481.688 | 6712.247 | — | 13655.769 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | — | 2395.396 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2830.402 | 2858.805 | 0 | 1 | 0 | pass |

- invalid_actor_command
