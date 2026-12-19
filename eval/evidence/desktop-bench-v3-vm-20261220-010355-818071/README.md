# hrns desktop text v3 · background · live · vm · 2026-12-19T16:06:41.165107+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4466d9ac1ce0a9339f92da5e0cf2993d99a8f366
Binary SHA-256 `6878b738c71e895896c29ea0a8c446b6450034c4f04219eb690bc52bc967e81f`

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
| L5-4 | en-US | — | — | — | — | — | 1795.259 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 1940.167 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | 15808.502 | 21713.316 | 21858.64 | — | 39518.299 | 6 | 7 | 0 | fail |
| L5-5 | ja-JP | — | 14645.391 | 20337.353 | 20476.115 | — | 39016.233 | 6 | 7 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- not_all_requests_checked

- send_dispatched

- unsupported_multi_app
