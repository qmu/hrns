# hrns desktop text v3 · background + drive · live · vm · 2026-12-21T12:37:32.124918+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e9db7dcef0981711c5114df4b980ef1fb8e7458e
Binary SHA-256 `e0a4213b25c003c287361c8935e0a9638b212589edd8f72493c553a99ec7329b`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 12530.563 | 17851.651 | 18107.755 | — | 60242.949 | 15 | 14 | 0 | fail (duplicate_save) |
| L7-1 (background) | ja-JP | — | 11490.919 | 13791.622 | 14055.782 | — | 82752.068 | 22 | 23 | 0 | fail (duplicate_save) |
| L7-2 (background) | en-US | — | 1086.75 | 3271.253 | 3419.075 | — | 67592.036 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2440.423 | 5032.374 | 5169.295 | — | 69091.725 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 1086.092 | 1745.353 | 9358.209 | — | 9928.513 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 995.126 | 1655.249 | 6236.407 | — | 6758.028 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 8984.13 | 12292.698 | 12519.262 | — | 13304.453 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 5042.061 | 8108.576 | 8331.358 | — | 9291.356 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 5124.741 | — | — | — | 8629.15 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 4689.921 | 8175.024 | 8315.985 | — | 26235.177 | 6 | 6 | 12 | fail (effect_not_observed) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 18107.755 | 19114.295 | 3324.76 | 9946.238 | 60242.949 | — | — | — |
| L7-1 | ja-JP | 14055.782 | 15204.858 | 6580.617 | 8107.965 | 82752.068 | — | — | — |
| L7-2 | en-US | -6585.128 | -2730.311 | 3093.342 | 3477.897 | 67592.036 | 57587.833 | — | — |
| L7-2 | ja-JP | -4870.999 | -2720.131 | 3167.605 | 3579.986 | 69091.725 | 59051.431 | — | — |
| L7-3 | en-US | 9358.209 | 9875.152 | 9401.582 | 9401.582 | 9928.513 | — | 243.163 | — |
| L7-3 | ja-JP | 6236.407 | 6711.175 | 6129.779 | 6129.779 | 6758.028 | — | 133.108 | — |
| L7-4 | en-US | 12519.262 | — | 12624.742 | 12624.742 | 13304.453 | — | — | — |
| L7-4 | ja-JP | 8331.358 | — | 8926.374 | 8926.374 | 9291.356 | — | — | — |
| L7-5 | en-US | — | — | 8270.355 | 8270.355 | 8629.15 | — | — | — |
| L7-5 | ja-JP | 8315.985 | — | 8932.099 | 9028.623 | 26235.177 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- duplicate_save

- effect_not_observed

- outside_or_unobserved_canvas_input

- step_limit
