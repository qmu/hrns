# hrns desktop text v3 · background · live · vm · 2026-12-20T13:47:07.455012+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbaf34ca0ebae6b81988507fc3a1ca7b1fac1c21
Binary SHA-256 `0c5afb4ff7828ecad9b366651c0e55bc6cafb78aa5c2ba132f9fb030e8744f3f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 3339.891 | 2 | 3 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 5042.882 | 3 | 3 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 6648.613 | 3 | 3 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 6011.762 | 2 | 3 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 4324.624 | 2 | 2 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 3032.148 | 1 | 2 | 0 | fail |
| L5-4 | en-US | — | 2425.723 | 3466.403 | 3598.335 | — | 11140.888 | 3 | 4 | 0 | fail |
| L5-4 | ja-JP | — | 3529.988 | 4762.208 | 4888.04 | — | 36747.532 | 18 | 18 | 0 | fail |
| L5-5 | en-US | — | 3657.291 | 4855.145 | 4985.329 | — | 10541.27 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | — | — | — | — | 4849.843 | 2 | 3 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- invalid_actor_command

- mode_escalation_required

- not_all_requests_checked

- unsupported_background
