# hrns desktop text v3 · background · live · vm · 2026-12-19T15:27:54.543115+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 935088d0ee6c8008511cb1f9b87cd105341a6691
Binary SHA-256 `9733a4238844e9375229be2de5faf4f47927dca4473301cacc65a58519d161a8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-4 | en-US | — | — | — | — | — | 1619.255 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 985.435 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | 16375.6 | 21712.016 | 21844.918 | — | 23032.081 | 3 | 4 | 0 | fail |
| L5-5 | ja-JP | — | 13394.761 | 19372.152 | 19506.349 | — | 20680.827 | 3 | 4 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- not_all_requests_checked

- stopped_before_draft

- unsupported_multi_app
