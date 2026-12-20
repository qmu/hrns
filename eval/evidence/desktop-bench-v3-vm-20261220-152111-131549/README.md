# hrns desktop text v3 · background · live · vm · 2026-12-20T06:24:04.388688+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0c60d1cb8e82f4beb709f10f2484e2715324adc7
Binary SHA-256 `882ca3dc938d91ccd0871d2da8273d409f571ec36d6837cda11f909b259422aa`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 11475.139 | 2 | 2 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 23324.122 | 3 | 3 | 0 | fail |
| L5-2 | en-US | — | 15862.696 | 18059.086 | 18182.348 | — | 34256.633 | 5 | 6 | 0 | fail |
| L5-2 | ja-JP | — | 22867.412 | 25940.136 | 26065.474 | — | 51574.152 | 10 | 10 | 0 | pass |
| L5-3 | en-US | — | 14683.057 | 19815.241 | 19947.219 | — | 46803.187 | 4 | 6 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 23133.34 | 2 | 2 | 0 | fail |
| L5-4 | en-US | — | — | — | — | — | 633.164 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 925.275 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 7159.581 | 2 | 2 | 0 | fail |
| L5-5 | ja-JP | — | 15611.717 | 20345.571 | 20471.164 | — | 37059.968 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_timeout

- invalid_actor_command

- not_all_requests_checked

- stopped_before_draft
