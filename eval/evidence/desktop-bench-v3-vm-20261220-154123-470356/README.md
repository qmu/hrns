# hrns desktop text v3 · background · live · vm · 2026-12-20T06:44:26.978184+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d07a4eaea58ec1c164c26d1656502a5d9b0dc21c
Binary SHA-256 `c183b85622e51242c07d4e2ffb4fe49936ec4151aa5d2aa89040cec99692bc45`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 21447.166 | 3 | 3 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 13412.569 | 3 | 3 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 23859.961 | 3 | 3 | 0 | fail |
| L5-2 | ja-JP | — | 22058.465 | 25409.073 | 25546.659 | — | 54475.249 | 10 | 10 | 0 | pass |
| L5-3 | en-US | — | — | — | — | — | 8064.234 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | 9466.43 | 13282.063 | 13402.323 | — | 85901.109 | 9 | 10 | 0 | fail |
| L5-4 | en-US | — | — | — | — | — | 572.934 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 639.199 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 20935.485 | 2 | 2 | 0 | fail |
| L5-5 | ja-JP | — | 22110.636 | 25519.286 | 25646.153 | — | 51295.901 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_failed

- invalid_actor_command

- not_all_requests_checked

- stopped_before_draft

- unsupported_background
