# hrns desktop text v3 · background · live · vm · 2026-12-20T19:38:37.982999+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 44771dbcfa7da5ff9eb1a8dc73df9eaa5bbf0e1b
Binary SHA-256 `2d37f69ad6042fecdd35b49dc6910bb0a34ce884290887a5650f1f41eeed2377`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1528.096 | 2721.708 | 3127.592 | — | 11892.911 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 748.027 | 1397.255 | 1796.378 | — | 10594.299 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 2121.642 | 4471.995 | 4614.03 | — | 6244.114 | 1 | 2 | 0 | fail |
| L4-2 | ja-JP | — | 2880.895 | 5242.014 | 5371.966 | — | 20306.996 | 5 | 7 | 0 | fail |
| L4-3 | en-US | — | 1164.11 | 1880.606 | 2160.164 | — | 3153.474 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 1047.58 | 1769.053 | 2038.405 | — | 2859.887 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 2541.695 | — | — | — | 6414.047 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 2595.192 | — | — | — | 5735.763 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 4467.485 | 4504.922 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 2974.585 | 3009.439 | 0 | 1 | 0 | pass |

- confirmation_required

- unsupported_background
