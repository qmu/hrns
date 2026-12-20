# hrns desktop text v3 · background · live · vm · 2026-12-20T12:30:38.388279+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 11c2386358b23078b8820d41f4353c250aac97e9
Binary SHA-256 `86910dce88295620ba9334dcd503bc93506c7647b9983176e6905c049fc4f7b6`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2582.633 | 3505.327 | 3905.303 | — | 9857.439 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1052.39 | 1701.334 | 2097.094 | — | 8689.352 | 7 | 2 | 6 | pass |
| L4-2 | en-US | — | 1647.827 | 2803.259 | 2933.156 | — | 14567.034 | 6 | 9 | 0 | fail |
| L4-2 | ja-JP | — | 1294.406 | 2510.827 | 2646.718 | — | 4295.354 | 2 | 3 | 0 | fail |
| L4-3 | en-US | — | 676.471 | 1392.167 | — | — | 2915.755 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 820.901 | 1547.995 | 2672.201 | — | 3394.202 | 4 | 0 | 0 | pass |
| L4-4 | en-US | — | 1508.341 | 3084.325 | 3309.308 | — | 8510.661 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 2182.108 | 3640.466 | 3879.367 | — | 9602.908 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 1289.59 | 1300.743 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 2091.716 | 2108.348 | 0 | 1 | 0 | fail |

- confirmation_required

- invalid_actor_command

- native state or operation mismatch

- unsupported_background
