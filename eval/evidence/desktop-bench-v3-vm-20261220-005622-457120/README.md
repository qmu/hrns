# hrns desktop text v3 · background · offline · vm · 2026-12-19T15:59:16.333587+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4466d9ac1ce0a9339f92da5e0cf2993d99a8f366
Binary SHA-256 `6878b738c71e895896c29ea0a8c446b6450034c4f04219eb690bc52bc967e81f`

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
| L5-4 | en-US | — | 753.686 | 754.312 | 1081.402 | — | 2101.984 | 3 | 0 | 0 | fail |
| L5-4 | ja-JP | — | 715.087 | 725.212 | 876.334 | — | 6869.426 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 1618.679 | 1623.975 | 1751.224 | — | 3981.754 | 6 | 1 | 0 | fail |
| L5-5 | ja-JP | — | 927.628 | 933.026 | 1074.767 | — | 3178.468 | 6 | 1 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- not_all_requests_checked

- send_dispatched

- unsupported_multi_app
