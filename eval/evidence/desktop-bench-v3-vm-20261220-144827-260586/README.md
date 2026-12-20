# hrns desktop text v3 · background · offline · vm · 2026-12-20T05:51:07.701179+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6b4f031d5daa5c990ef2a1a31e7a2f683b38ffcd
Binary SHA-256 `4415f2c6138007ce906f76a55206dd3d47a596c9ab665879cdaf9bdb131fc235`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 907.251 | 918.484 | 1067.069 | — | 11054.841 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1532.251 | 1532.742 | 1683.066 | — | 11486.262 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1214.482 | 1216.633 | 1354.314 | — | 4470.822 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1253.171 | 1253.513 | 1394.906 | — | 4379.769 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 694.158 | 700.713 | 826.697 | — | 4443.035 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 567.932 | 575.321 | 712.403 | — | 4342.097 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 437.19 | 447.391 | 604.856 | — | 6949.664 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 476.874 | 487.119 | 629.727 | — | 6024.861 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 803.973 | 818.481 | 946.683 | — | 2850.11 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 754.164 | 754.638 | 881.862 | — | 2759.673 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
