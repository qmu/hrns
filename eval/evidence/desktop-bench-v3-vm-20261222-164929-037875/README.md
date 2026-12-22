# hrns desktop text v3 · background · live · vm · 2026-12-22T07:50:13.767383+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f290a7b2b4f730e18861089a0c15546a92f85932
Binary SHA-256 `ec772aec170200ef9e12cf78e01122318ef5cbaa3a7a81351eee21573f4c00f9`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 6444.469 | 8382.091 | 8617.338 | — | 53647.946 | 24 | 25 | 0 | fail |
| L5-1 | ja-JP | — | 4861.924 | 6555.345 | 6778.075 | — | 52613.408 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 6514.408 | 9481.336 | 9611.521 | — | 23583.055 | 8 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 9387.167 | 12132.014 | 12264.576 | — | 25049.754 | 7 | 10 | 0 | fail |
| L5-3 | en-US | — | 3772.97 | 5807.595 | 5933.239 | — | 30375.206 | 10 | 11 | 0 | pass |
| L5-3 | ja-JP | — | 4215.028 | 6306.538 | 6437.928 | — | 62038.438 | 17 | 16 | 0 | fail |
| L5-4 | en-US | — | 2104.73 | 3973.64 | 4133.245 | — | 15831.236 | 5 | 6 | 0 | fail |
| L5-4 | ja-JP | — | 4194.364 | 6565.909 | 6726.421 | — | 13854.937 | 3 | 4 | 0 | fail |
| L5-5 | en-US | — | 6189.261 | 8191.681 | 8323.452 | — | 14690.85 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 4737.199 | 6673.75 | 6817.339 | — | 13344.413 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- decision_unavailable

- not_all_requests_checked

- overlay_draw_timeout
