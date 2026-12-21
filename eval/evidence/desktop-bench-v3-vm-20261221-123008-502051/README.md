# hrns desktop text v3 · background + drive · live · vm · 2026-12-21T03:33:21.581418+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5925f82d4db685d9f192714a9972fef456ed7a28
Binary SHA-256 `c42c9d4d71d00223eead521eb5052528f5f3d6863086c40c448ed9f23aa910f3`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 12770.392 | 15438.864 | 15648.419 | — | 46529.948 | 11 | 14 | 0 | fail (confirmation_required) |
| L7-1 (background) | ja-JP | — | 11574.135 | 13868.457 | 14064.13 | — | 74724.886 | 19 | 21 | 0 | fail (confirmation_required) |
| L7-2 (background) | en-US | — | 819.944 | 2889.524 | 3033.026 | — | 65708.998 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2454.843 | 4978.577 | 5123.183 | — | 66794.943 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 589.623 | 1248.279 | 9319.94 | — | 9781.618 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 725.563 | 1379.85 | 6340.816 | — | 6853.528 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 6854.598 | 9392.664 | 9618.983 | — | 10581.476 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 6771.018 | 9660.168 | 9904.507 | — | 10921.405 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 4221.828 | 6330.158 | 6470.256 | — | 22401.357 | 6 | 6 | 12 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 5340.504 | — | — | — | 10238.886 | 1 | 2 | 2 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 15648.419 | 16700.625 | 4663.812 | 9771.843 | 46529.948 | — | — | — |
| L7-1 | ja-JP | 14064.13 | 14882.987 | 5815.534 | 9230.23 | 74724.886 | — | — | — |
| L7-2 | en-US | -7007.15 | -2593.449 | 3091.13 | 3417.263 | 65708.998 | 55668.822 | — | — |
| L7-2 | ja-JP | -4892.908 | -2694.326 | 3096.34 | 3481.579 | 66794.943 | 56778.852 | — | — |
| L7-3 | en-US | 9319.94 | 9744.115 | 9472.734 | 9472.734 | 9781.618 | — | 207.455 | — |
| L7-3 | ja-JP | 6340.816 | 6824.343 | 6434.858 | 6434.858 | 6853.528 | — | 224.725 | — |
| L7-4 | en-US | 9618.983 | — | 10191.625 | 10191.625 | 10581.476 | — | — | — |
| L7-4 | ja-JP | 9904.507 | — | 10437.409 | 10437.409 | 10921.405 | — | — | — |
| L7-5 | en-US | 6470.256 | — | 7296.47 | 9347.475 | 22401.357 | — | — | — |
| L7-5 | ja-JP | — | — | 9848.45 | 9848.45 | 10238.886 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- effect_not_observed

- outside_or_unobserved_canvas_input

- step_limit
