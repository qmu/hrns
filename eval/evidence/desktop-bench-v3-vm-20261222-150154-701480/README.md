# hrns desktop text v3 · background · live · vm · 2026-12-22T06:02:29.281819+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 5873.117 | 7761.209 | 7976.553 | — | 58364.308 | 24 | 25 | 0 | fail |
| L5-1 | ja-JP | — | 6232.055 | 8010.145 | 8190.545 | — | 56091.356 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 7557.332 | 10603.378 | 10737.928 | — | 25899.546 | 8 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 8071.691 | 11390.548 | 11523.234 | — | 29737.894 | 11 | 11 | 0 | pass |
| L5-3 | en-US | — | 3638.786 | 5912.506 | 6039.567 | — | 25691.383 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 4102.757 | 6360.777 | 6496.937 | — | 26339.426 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2198.263 | 4558.438 | 4715.821 | — | 44759.709 | 18 | 17 | 0 | fail |
| L5-4 | ja-JP | — | 1840.603 | 4014.669 | 4170.718 | — | 36987.552 | 14 | 14 | 0 | fail |
| L5-5 | en-US | — | 5130.826 | 7202.11 | 7333.234 | — | 13632.7 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 4445.576 | 6504.284 | 6642.021 | — | 13144.749 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- decision_unavailable

- effect_not_observed
