# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T00:21:11.530939+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bd19dc03f08ee56bda8af0d351caf218ace64b4
Binary SHA-256 `530c179cdeba878df7e20ca22d540778ae0af83bd1d943f29f2533ca2f543cc1`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1240.872 | 1241.385 | 1983.455 | — | 9634.853 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1759.866 | 1761.943 | 1909.758 | — | 9762.382 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 483.67 | 497.392 | 650.134 | 10208.024 | 10219.588 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 560.453 | 588.961 | 730.574 | 10288.613 | 10300.701 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9339.076 | 9348.979 | 9571.068 | — | 10349.758 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6127.994 | 6137.596 | 6361.662 | — | 6839.814 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 476.353 | 521.469 | 739.679 | — | 1581.065 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 480.283 | 528.924 | 775.593 | — | 1634.103 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 551.562 | 581.988 | 729.196 | — | 5274.485 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 535.511 | 574.519 | 728.167 | — | 5114.781 | 12 | 0 | 14 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1983.455 | 2581.675 | 865.766 | 930.536 | 9634.853 | — | — | — |
| L7-1 | ja-JP | 1909.758 | 2555.993 | 832.801 | 1033.788 | 9762.382 | — | — | — |
| L7-2 | en-US | -9375.864 | -8682.955 | 951.224 | 1120.454 | 10219.588 | 193.59 | — | — |
| L7-2 | ja-JP | -9310.592 | -8745.271 | 1013.363 | 1140.163 | 10300.701 | 259.535 | — | — |
| L7-3 | en-US | 9571.068 | 10339.23 | 1095.247 | 1163.559 | 10349.758 | — | 466.753 | — |
| L7-3 | ja-JP | 6361.662 | 6829.498 | 1114.25 | 1147.984 | 6839.814 | — | 242.259 | — |
| L7-4 | en-US | 739.679 | — | 1307.716 | 1307.716 | 1581.065 | — | — | — |
| L7-4 | ja-JP | 775.593 | — | 1367.157 | 1367.157 | 1634.103 | — | — | — |
| L7-5 | en-US | 729.196 | 1425.298 | 785.685 | 1068.483 | 5274.485 | — | — | 55.141 |
| L7-5 | ja-JP | 728.167 | 1424.805 | 777.328 | 1093.844 | 5114.781 | — | — | 57.637 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
