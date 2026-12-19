# hrns desktop text v3 · background · offline · vm · 2026-12-19T19:08:07.247223+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b7771c9f92e90756a0ccc62e5ebbc64c622f1648
Binary SHA-256 `6a6d5278d4c9a561868dd38095ecf8ce3e6f75a171265a70f9ee573982b2ce9d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1105.211 | 1117.473 | 1815.944 | — | 11525.953 | 24 | 1 | 0 | fail |
| L5-1 | ja-JP | — | 1499.66 | 1506.089 | 1659.753 | — | 11094.421 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1171.604 | 1173.626 | 1305.764 | — | 4415.829 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1150.431 | 1152.603 | 1285.054 | — | 4327.777 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 681.671 | 687.502 | 817.097 | — | 4750.849 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 573.474 | 579.295 | 708.575 | — | 4296.757 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 523.989 | 524.512 | 668.318 | — | 7122.993 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 510.408 | 522.496 | 664.544 | — | 5989.144 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 711.338 | 718.043 | 848.056 | — | 2728.909 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 724.995 | 731.629 | 860.519 | — | 2768.987 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- calculator_bypassed_or_wrong_history
