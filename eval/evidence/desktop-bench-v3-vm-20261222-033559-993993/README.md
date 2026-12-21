# hrns desktop text v3 · background · live · vm · 2026-12-21T18:39:00.448364+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ebfea7542bded9144a382d5469a0f54c69ad1a6b
Binary SHA-256 `71e1dc8a0ecdcecc8f9e304d19510358e33fdfae6de92e5c4865b94e1b320e48`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 8505.504 | 11276.698 | 11444.807 | — | 84378.817 | 24 | 27 | 0 | fail |
| L5-1 | ja-JP | — | 6306.8 | 8988.091 | 9205.42 | — | 76909.205 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 9437.519 | 12369.181 | 12510.727 | — | 39809.837 | 8 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 9680.972 | 16492.14 | 16626.965 | — | 43783.724 | 11 | 11 | 0 | fail |
| L5-3 | en-US | — | 4559.965 | 12045.764 | 12180.575 | — | 44927.026 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 5137.01 | 12667.765 | 12797.296 | — | 44475.835 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2636.194 | 6250.21 | 6428.999 | — | 60879.586 | 18 | 17 | 0 | fail |
| L5-4 | ja-JP | — | 2708.703 | 6829.163 | 6975.997 | — | 51095.06 | 14 | 14 | 0 | fail |
| L5-5 | en-US | — | 5447.053 | 9926.983 | 10060.667 | — | 27170.048 | 6 | 7 | 0 | fail |
| L5-5 | ja-JP | — | 6857.84 | 10503.037 | 10638.997 | — | 21649.746 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- confirmation_required

- decision_unavailable

- effect_not_observed
