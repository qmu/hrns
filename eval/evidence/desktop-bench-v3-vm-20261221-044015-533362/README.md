# hrns desktop text v3 · background · live · vm · 2026-12-20T19:43:42.850511+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 44771dbcfa7da5ff9eb1a8dc73df9eaa5bbf0e1b
Binary SHA-256 `2d37f69ad6042fecdd35b49dc6910bb0a34ce884290887a5650f1f41eeed2377`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 9458.506 | — | — | — | 12258.744 | 3 | 4 | 0 | fail |
| L5-1 | ja-JP | — | 7726.352 | — | — | — | 10741.421 | 3 | 4 | 0 | fail |
| L5-2 | en-US | — | 11905.103 | 14670.683 | 14825.564 | — | 32918.51 | 7 | 10 | 0 | fail |
| L5-2 | ja-JP | — | 9014.416 | 12307.462 | 12434.35 | — | 31472.64 | 7 | 10 | 0 | fail |
| L5-3 | en-US | — | 5011.654 | 9031.913 | 9158.514 | — | 33455.687 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 5203.762 | 9243.854 | 9365.792 | — | 34437.368 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 1834.799 | — | — | — | 5103.874 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2112.448 | — | — | — | 6473.035 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 6072.96 | 9361.028 | 9504.231 | — | 18367.394 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 5772.21 | 10105.557 | 10261.873 | — | 23693.911 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- confirmation_required

- not_all_requests_checked
