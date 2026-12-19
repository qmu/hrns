# hrns desktop text v3 · background · offline · vm · 2026-12-19T14:16:35.273990+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b177216857187ea5ecc65df286668952d5a39fe
Binary SHA-256 `accb30d71b13fbe5a49500bb03c49e1f9c28aabdab663afc9f7b53445fa762f0`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted queue replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-4 | en-US | — | 817.819 | 903.55 | 1086.3 | — | 3269.088 | 5 | 0 | 0 | fail |
| L5-4 | ja-JP | — | 504.416 | 514.148 | 659.756 | — | 6642.982 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |
| L5-5 | ja-JP | — | — | — | — | — | — | — | — | — | fail (unsupported_multi_app) |

--list-tools: operate_desktop requires one target_app (string), no target set

- not_all_requests_checked

- unsupported_multi_app
