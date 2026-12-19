# hrns desktop text v3 · background · live · vm · 2026-12-19T16:58:41.396288+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 92d67f4c481394274818ac1ac173225547faaf95
Binary SHA-256 `699262776ae67297e9a6a5ff74cc30858e6807bf14539fb9896d81b241ad4157`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | en-US | — | 16081.276 | 22013.858 | 22145.92 | — | 55345.334 | 8 | 10 | 0 | fail |
| L5-2 | ja-JP | — | 19388.663 | 25836.127 | 25970.795 | — | 55973.404 | 8 | 10 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-4 | en-US | — | — | — | — | — | 712.828 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 620.358 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | 14275.58 | 20673.737 | 20806.405 | — | 39011.312 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 15947.851 | 23070.569 | 23213.675 | — | 42781.797 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- incident_fields_mismatched

- not_all_requests_checked

- unsupported_background

- unsupported_multi_app
