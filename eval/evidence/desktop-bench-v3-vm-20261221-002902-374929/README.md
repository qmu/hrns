# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T15:32:03.847919+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 49fd7d4f2b524e0af62d367750043dc5f69f3962
Binary SHA-256 `c0c4665447988f83a49f114e7a565d3012fe86fb288c97294e83698cfa4ca898`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 30030.314 | 5 | 8 | 0 | fail (invalid_actor_command) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 6605.23 | 1 | 2 | 0 | fail (app_not_bound) |
| L7-2 (background) | en-US | — | 990.436 | 2848.695 | 2993.087 | — | 3916.609 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 1586.177 | 2903.798 | 3037.971 | — | 3843.714 | 2 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 581.37 | 1243.537 | 1469.742 | — | 12152.936 | 5 | 3 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 772.443 | 1428.723 | 1655.695 | — | 11183.167 | 4 | 2 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | 14082.58 | 15519.075 | 15724.775 | — | 16627.187 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 16029.576 | 17407.148 | 17739.756 | — | 18774.188 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 7267.975 | 8295.113 | 8453.817 | — | 28282.092 | 6 | 9 | 9 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 7141.667 | 8479.071 | 8820.108 | — | 9726.415 | 1 | 3 | 1 | fail (unexpected_game_input) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 6450.058 | 7998.647 | 30030.314 | — | — | — |
| L7-1 | ja-JP | — | — | 6064.903 | 6064.903 | 6605.23 | — | — | — |
| L7-2 | en-US | — | — | 3506.211 | 3506.211 | 3916.609 | — | — | — |
| L7-2 | ja-JP | — | — | 3438.232 | 3438.232 | 3843.714 | — | — | — |
| L7-3 | en-US | 1469.742 | — | 2680.272 | 7325.821 | 12152.936 | — | -7641.096 | — |
| L7-3 | ja-JP | 1655.695 | — | 2058.401 | 8664.071 | 11183.167 | — | -4463.513 | — |
| L7-4 | en-US | 15724.775 | — | 16339.944 | 16339.944 | 16627.187 | — | — | — |
| L7-4 | ja-JP | 17739.756 | — | 18287.388 | 18287.388 | 18774.188 | — | — | — |
| L7-5 | en-US | 8453.817 | — | 8983.343 | 9770.404 | 28282.092 | — | — | — |
| L7-5 | ja-JP | 8820.108 | — | 9014.551 | 9014.551 | 9726.415 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- early_on

- effect_not_observed

- invalid_actor_command

- outside_or_unobserved_canvas_input

- unexpected_game_input

- unsupported_streaming_text
