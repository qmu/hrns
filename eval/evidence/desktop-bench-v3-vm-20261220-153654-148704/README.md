# hrns desktop text v3 · background · live · vm · 2026-12-20T06:39:56.243790+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d07a4eaea58ec1c164c26d1656502a5d9b0dc21c
Binary SHA-256 `c183b85622e51242c07d4e2ffb4fe49936ec4151aa5d2aa89040cec99692bc45`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1291.064 | — | — | — | 1304.462 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 1409.684 | — | — | — | 1437.937 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 4238.809 | 7486.568 | 7615.895 | — | 16149.428 | 2 | 3 | 0 | fail |
| L4-2 | ja-JP | — | 3484.231 | 6651.03 | 6782.255 | — | 10510.809 | 2 | 3 | 0 | fail |
| L4-3 | en-US | — | 1184.239 | — | — | — | 1196.759 | 2 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 598.9 | — | — | — | 612.93 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 2634.004 | 8049.052 | 8275.347 | — | 9554.483 | 3 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 4282.725 | 13978.288 | 14209.706 | — | 15544.248 | 3 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 2026.976 | 2053.536 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 7504.013 | 7524.972 | 0 | 1 | 0 | pass |

- confirmation_required

- unsupported_background
