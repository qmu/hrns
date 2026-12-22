# hrns desktop text v3 · background · live · vm · 2026-12-22T06:09:30.359378+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 7593.055 | 10430.071 | 10621.649 | — | 87456.933 | 24 | 25 | 0 | fail |
| L5-1 | ja-JP | — | 6130.417 | 9842.511 | 10039.467 | — | 21639.221 | 7 | 8 | 0 | fail |
| L5-2 | en-US | — | 9238.893 | 12246.198 | 12380.874 | — | 32347.063 | 10 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 8522.895 | 12237.342 | 12373.564 | — | 35019.999 | 8 | 10 | 0 | pass |
| L5-3 | en-US | — | 5057.896 | 9350.56 | 9490.823 | — | 29805.529 | 6 | 9 | 0 | fail |
| L5-3 | ja-JP | — | 4021.865 | 8740.744 | 8878.705 | — | 37223.48 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2275.391 | 5621.078 | 5806.944 | — | 35082.296 | 10 | 10 | 0 | fail |
| L5-4 | ja-JP | — | 1921.78 | 5696.64 | 5859.232 | — | 48226.399 | 14 | 14 | 0 | fail |
| L5-5 | en-US | — | 5955.648 | 9326.469 | 9460.705 | — | 24224.528 | 6 | 7 | 0 | fail |
| L5-5 | ja-JP | — | 7211.194 | 11254.718 | 11384.508 | — | 20556.832 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- decision_unavailable

- effect_not_observed

- not_all_requests_checked

- overlay_draw_timeout
