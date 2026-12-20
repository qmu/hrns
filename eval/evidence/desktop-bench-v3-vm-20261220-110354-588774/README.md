# hrns desktop text v3 · background · offline · vm · 2026-12-20T02:06:29.546695+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fceb26dc2f93e6dbede031160f50d348a704de6
Binary SHA-256 `b765213522e74a8e8a6d83da1fcf0f23a095fd3aa36e9425ff506a6365e1be2c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1171.283 | 1191.649 | 1342.23 | — | 11363.401 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 912.145 | 912.634 | 1065.063 | — | 11690.629 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1198.683 | 1200.975 | 1343.296 | — | 4439.313 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1169.039 | 1169.386 | 1314.214 | — | 4347.012 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 657.314 | 663.158 | 796.358 | — | 4336.068 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 567.541 | 567.894 | 697.811 | — | 4278.264 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 461.751 | 471.84 | 613.461 | — | 7002.643 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 498.344 | 510.0 | 650.725 | — | 6034.54 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 775.458 | 781.92 | 910.628 | — | 2784.615 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 715.43 | 722.294 | 850.82 | — | 2739.614 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
