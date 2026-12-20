# hrns desktop text v3 · background · live · vm · 2026-12-20T13:42:45.452345+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbaf34ca0ebae6b81988507fc3a1ca7b1fac1c21
Binary SHA-256 `0c5afb4ff7828ecad9b366651c0e55bc6cafb78aa5c2ba132f9fb030e8744f3f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 745.475 | 1636.011 | 2042.829 | — | 8010.458 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 675.974 | 1328.623 | 1717.935 | — | 7839.134 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1299.634 | 3157.722 | 3283.215 | — | 12307.376 | 5 | 7 | 0 | fail |
| L4-2 | ja-JP | — | 2754.058 | 4290.002 | 4420.324 | — | 17888.983 | 7 | 9 | 0 | pass |
| L4-3 | en-US | — | 587.741 | 1304.953 | — | — | 2978.695 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 611.477 | 1332.64 | — | — | 2847.519 | 3 | 0 | 0 | fail |
| L4-4 | en-US | — | 1128.55 | 2658.008 | 2905.47 | — | 9792.051 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 1929.101 | 3921.041 | 4146.598 | — | 12745.11 | 6 | 6 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 2443.61 | 2462.566 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 1170.655 | 1187.247 | 0 | 1 | 0 | fail |

- confirmation_required

- effect_not_observed

- native state or operation mismatch

- unsupported_background
