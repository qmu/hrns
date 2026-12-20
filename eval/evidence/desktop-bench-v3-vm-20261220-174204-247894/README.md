# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T08:44:56.399944+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision da25e13da5aa41bdbbbb73831021ff686bbfaf76
Binary SHA-256 `4d6e3c72589dd46aac5bddfb8e2db8126ca9b10bb912ae5de1d31c0d0e1d8e1e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1288.491 | 1295.468 | 1447.285 | — | 9459.517 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1550.366 | 1552.734 | 1703.555 | — | 11065.964 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 595.996 | 621.852 | 766.169 | 10329.325 | 10355.179 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 583.341 | 616.94 | 782.003 | 10263.206 | 10282.246 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9425.605 | 9435.361 | 9661.578 | — | 10412.954 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6140.645 | 6152.523 | 6375.918 | — | 6853.13 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 651.642 | 710.767 | 938.335 | — | 1865.981 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 711.459 | 792.874 | 1039.107 | — | 1930.493 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 640.392 | 672.873 | 828.142 | — | 5859.14 | 12 | 0 | 12 | pass |
| L7-5 (drive) | ja-JP | — | 581.863 | 617.297 | 773.415 | — | 5464.226 | 12 | 0 | 15 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1447.285 | 2057.794 | 907.576 | 980.113 | 9459.517 | — | — | — |
| L7-1 | ja-JP | 1703.555 | 2381.325 | 934.703 | 1135.495 | 11065.964 | — | — | — |
| L7-2 | en-US | -9248.449 | -8509.081 | 989.355 | 1150.643 | 10355.179 | 340.561 | — | — |
| L7-2 | ja-JP | -9232.528 | -8635.324 | 959.149 | 1138.926 | 10282.246 | 267.715 | — | — |
| L7-3 | en-US | 9661.578 | 10402.016 | 1094.048 | 1186.601 | 10412.954 | — | 546.099 | — |
| L7-3 | ja-JP | 6375.918 | 6832.758 | 1101.087 | 1183.886 | 6853.13 | — | 272.77 | — |
| L7-4 | en-US | 938.335 | — | 1499.941 | 1499.941 | 1865.981 | — | — | — |
| L7-4 | ja-JP | 1039.107 | — | 1491.226 | 1491.226 | 1930.493 | — | — | — |
| L7-5 | en-US | 828.142 | 1565.791 | 960.964 | 1144.023 | 5859.14 | — | — | 53.841 |
| L7-5 | ja-JP | 773.415 | 1348.503 | 834.246 | 1016.462 | 5464.226 | — | — | 98.481 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
