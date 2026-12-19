# hrns desktop text v3 · background · offline · vm · 2026-12-19T16:44:03.723064+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 92d67f4c481394274818ac1ac173225547faaf95
Binary SHA-256 `699262776ae67297e9a6a5ff74cc30858e6807bf14539fb9896d81b241ad4157`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | en-US | — | 1427.013 | 1435.006 | 2097.957 | — | 6558.821 | 8 | 1 | 0 | fail |
| L5-2 | ja-JP | — | 1241.393 | 1243.711 | 1380.243 | — | 5992.215 | 8 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-4 | en-US | — | 580.399 | 602.555 | 760.923 | — | 7138.972 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 476.24 | 487.115 | 631.234 | — | 6003.398 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 786.209 | 793.1 | 946.026 | — | 2849.56 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 652.162 | 657.319 | 789.844 | — | 2664.745 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- incident_fields_mismatched

- unsupported_background

- unsupported_multi_app
