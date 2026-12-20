# hrns desktop text v3 · background · live · vm · 2026-12-20T15:23:10.071551+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 49fd7d4f2b524e0af62d367750043dc5f69f3962
Binary SHA-256 `c0c4665447988f83a49f114e7a565d3012fe86fb288c97294e83698cfa4ca898`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 9361.08 | 11348.666 | 11500.023 | — | 79269.566 | 24 | 27 | 0 | fail |
| L5-1 | ja-JP | — | 10339.439 | 12599.27 | 12749.847 | — | 22544.599 | 5 | 8 | 0 | fail |
| L5-2 | en-US | — | 14694.007 | 16324.384 | 16459.391 | — | 32025.76 | 8 | 15 | 0 | fail |
| L5-2 | ja-JP | — | 11518.703 | 13173.209 | 13305.897 | — | 30123.985 | 10 | 13 | 0 | pass |
| L5-3 | en-US | — | 7056.417 | 8655.773 | 8789.541 | — | 41520.556 | 10 | 13 | 0 | fail |
| L5-3 | ja-JP | — | 5852.688 | 7618.819 | 7747.197 | — | 44841.034 | 10 | 14 | 0 | fail |
| L5-4 | en-US | — | 5043.398 | — | — | — | 7437.706 | 1 | 3 | 0 | fail |
| L5-4 | ja-JP | — | 2797.577 | — | — | — | 5111.047 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 9260.003 | 11228.398 | 11357.688 | — | 19314.099 | 6 | 9 | 0 | fail |
| L5-5 | ja-JP | — | 14433.569 | 15945.681 | 16078.383 | — | 31880.095 | 8 | 13 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- confirmation_required

- decision_unavailable

- invalid_actor_command

- not_all_requests_checked

- unsupported_background
