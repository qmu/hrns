# hrns desktop text v3 · background · live · vm · 2026-12-20T09:10:38.522738+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3bad681b039b8aea1dab5e31dbef8dabc56457d5
Binary SHA-256 `17fdab3030d9ded8b14cb21468bea1fa93d84217ce8c5fc5f8b1782d19daf288`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 21019.773 | 23501.355 | 23645.714 | — | 86997.064 | 13 | 13 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 33009.258 | 3 | 3 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 5356.503 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 23018.466 | 3 | 3 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 17523.299 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | 25019.823 | 28434.718 | 28570.612 | — | 51639.779 | 3 | 4 | 0 | fail |
| L5-4 | en-US | — | 6663.557 | — | — | — | 16480.512 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 6500.233 | — | — | — | 16908.458 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 14380.803 | 20327.073 | 20466.343 | — | 39103.836 | 4 | 5 | 0 | fail |
| L5-5 | ja-JP | — | 18855.618 | 23291.251 | 23421.227 | — | 40551.115 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_failed

- invalid_actor_command

- not_all_requests_checked

- stopped_before_draft
