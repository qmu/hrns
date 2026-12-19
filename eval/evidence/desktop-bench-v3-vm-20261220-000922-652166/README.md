# hrns desktop text v3 · background · offline · vm · 2026-12-19T15:12:04.715439+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 935088d0ee6c8008511cb1f9b87cd105341a6691
Binary SHA-256 `9733a4238844e9375229be2de5faf4f47927dca4473301cacc65a58519d161a8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted queue and mail replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-4 | en-US | — | 690.679 | 765.421 | 943.91 | — | 1890.582 | 3 | 0 | 0 | fail |
| L5-4 | ja-JP | — | 657.518 | 667.784 | 821.241 | — | 6687.376 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 1800.466 | 1806.68 | 1934.361 | — | 2797.731 | 3 | 0 | 0 | fail |
| L5-5 | ja-JP | — | 782.599 | 783.213 | 916.193 | — | 1896.544 | 3 | 0 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- not_all_requests_checked

- unsupported_background

- unsupported_multi_app
