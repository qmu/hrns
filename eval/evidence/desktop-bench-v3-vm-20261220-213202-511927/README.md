# hrns desktop text v3 · background · live · vm · 2026-12-20T12:34:46.026853+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 11c2386358b23078b8820d41f4353c250aac97e9
Binary SHA-256 `86910dce88295620ba9334dcd503bc93506c7647b9983176e6905c049fc4f7b6`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 3425.127 | 2 | 2 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 8896.564 | 4 | 4 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 1718.293 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 7627.14 | 2 | 2 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 2523.739 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 3592.505 | 1 | 1 | 0 | fail |
| L5-4 | en-US | — | 3656.654 | 4799.474 | 4938.387 | — | 25752.708 | 12 | 12 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 1659.497 | 1 | 1 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 3488.209 | 2 | 2 | 0 | fail |
| L5-5 | ja-JP | — | 4171.027 | 5818.64 | 5951.202 | — | 11704.636 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- invalid_actor_command

- not_all_requests_checked

- stopped_before_draft

- unsupported_background
