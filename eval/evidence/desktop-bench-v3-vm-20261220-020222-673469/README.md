# hrns desktop text v3 · background · live · vm · 2026-12-19T17:04:57.459565+00:00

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
| L5-2 | en-US | — | — | — | — | — | 13531.927 | 4 | 3 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 16952.921 | 4 | 3 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L5-4 | en-US | — | — | — | — | — | 841.198 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | 12312.314 | 23491.914 | 23654.176 | — | 34819.332 | 3 | 4 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 8437.212 | 3 | 2 | 0 | fail |
| L5-5 | ja-JP | — | — | — | — | — | 8947.067 | 3 | 2 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- not_all_requests_checked

- stopped_before_draft

- unsupported_background

- unsupported_multi_app
