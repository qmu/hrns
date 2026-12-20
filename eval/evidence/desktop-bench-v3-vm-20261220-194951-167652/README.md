# hrns desktop text v3 · background · live · vm · 2026-12-20T10:52:36.233203+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ce7374955ea35543750baa0b852b2681c82f857b
Binary SHA-256 `bc15ccbf2f2c8fb211b2bc7ed695e0f8eea22936c09d850d5bd45ee25d437eca`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 5081.87 | 6395.575 | 6548.962 | — | 16161.129 | 7 | 7 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 2744.402 | 2 | 2 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 2071.11 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 4978.512 | 2 | 2 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 1571.213 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 1479.863 | 1 | 1 | 0 | fail |
| L5-4 | en-US | — | 4946.223 | 6359.638 | 6502.685 | — | 13016.778 | 3 | 4 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 1822.745 | 1 | 1 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 5660.992 | 3 | 3 | 0 | fail |
| L5-5 | ja-JP | — | 5821.544 | 7404.52 | 7533.592 | — | 13323.779 | 7 | 8 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- invalid_actor_command

- not_all_requests_checked

- stopped_before_draft

- unsupported_background
