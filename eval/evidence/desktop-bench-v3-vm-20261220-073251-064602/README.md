# hrns desktop text v3 · background + drive · offline · vm · 2026-12-19T22:35:34.068493+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9631631646fb8d51ae539f05794623c061e7c63c
Binary SHA-256 `219cf689e85eaba4f665b63762a93990f77e54495c01efb47f124c2b8fd0f9df`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1262.081 | 1268.499 | 2016.133 | — | 9452.833 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1247.237 | 1249.304 | 1401.475 | — | 10034.253 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 483.949 | 498.487 | 640.119 | 10289.6 | 10301.716 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 468.423 | 481.765 | 619.435 | 10284.73 | 10301.053 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9346.913 | 9356.05 | 9580.954 | — | 10068.69 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6135.039 | 6144.01 | 6365.376 | — | 6851.763 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 493.51 | 528.043 | 677.009 | — | 1323.172 | 3 | 0 | 4 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 461.553 | 507.546 | 659.809 | — | 1455.839 | 3 | 0 | 4 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 479.035 | 520.401 | 677.472 | — | 5367.864 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 473.498 | 510.613 | 657.486 | — | 4838.543 | 12 | 0 | 12 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2016.133 | 2573.675 | 813.599 | 891.986 | 9452.833 | — | — | — |
| L7-1 | ja-JP | 1401.475 | 1970.762 | 840.914 | 1106.289 | 10034.253 | — | — | — |
| L7-2 | en-US | -9379.136 | -8693.351 | 947.45 | 1123.919 | 10301.716 | 282.461 | — | — |
| L7-2 | ja-JP | -9408.35 | -8868.009 | 912.528 | 1125.986 | 10301.053 | 273.268 | — | — |
| L7-3 | en-US | 9580.954 | 10056.481 | 1085.637 | 1159.84 | 10068.69 | — | 468.145 | — |
| L7-3 | ja-JP | 6365.376 | 6839.353 | 1097.944 | 1169.788 | 6851.763 | — | 243.299 | — |
| L7-4 | en-US | 677.009 | 1209.173 | 88.785 | 941.735 | 1323.172 | — | — | — |
| L7-4 | ja-JP | 659.809 | 1343.661 | 88.404 | 1086.311 | 1455.839 | — | — | — |
| L7-5 | en-US | 677.472 | 1366.754 | 928.065 | 1083.305 | 5367.864 | — | — | 67.08 |
| L7-5 | ja-JP | 657.486 | 1179.421 | 772.78 | 935.004 | 4838.543 | — | — | 67.026 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
