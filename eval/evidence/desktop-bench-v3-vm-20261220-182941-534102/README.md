# hrns desktop text v3 · background · live · vm · 2026-12-20T09:32:48.118746+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1f65253b232666cf736278616e66dcfc854ce2a0
Binary SHA-256 `5bd3e77620fb2af64fa5f7adaf2cfbab100ee9f98678f8a06e0f75cad1c757f8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 5403.724 | 3 | 3 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 1624.289 | 1 | 1 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 3300.813 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 3658.048 | 1 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 2557.508 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 1781.261 | 1 | 1 | 0 | fail |
| L5-4 | en-US | — | 2064.093 | 3168.75 | 3298.004 | — | 24417.275 | 11 | 12 | 0 | fail |
| L5-4 | ja-JP | — | 1839.278 | 3043.349 | 3176.159 | — | 12477.47 | 5 | 6 | 0 | fail |
| L5-5 | en-US | — | 5334.256 | 6672.246 | 6806.383 | — | 13812.151 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | — | — | — | — | 3422.266 | 2 | 2 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- invalid_actor_command

- mode_escalation_required

- not_all_requests_checked

- stopped_before_draft

- unsupported_background
