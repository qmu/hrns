# hrns desktop text v3 · background · offline · vm · 2026-12-20T10:45:34.781799+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0db46dab371e554f4e5b3d0e24c575d1513409dd
Binary SHA-256 `18c50641c4175a80754f4630d25cb3cee09d2df538c0699e2a2d9610f5d0fcaa`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1015.99 | 1026.319 | 1719.032 | — | 12296.192 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 782.921 | 790.536 | 943.005 | — | 10584.561 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1223.509 | 1225.761 | 1362.126 | — | 4554.938 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1343.937 | 1346.288 | 1479.793 | — | 4592.272 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 724.679 | 730.667 | 861.806 | — | 4833.466 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 613.931 | 621.037 | 753.286 | — | 4742.772 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 494.751 | 506.183 | 653.615 | — | 7144.491 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 462.445 | 474.093 | 626.402 | — | 6071.125 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 753.037 | 753.479 | 885.712 | — | 2835.451 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 761.344 | 778.244 | 909.981 | — | 2876.691 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
