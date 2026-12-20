# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T19:51:04.992631+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 44771dbcfa7da5ff9eb1a8dc73df9eaa5bbf0e1b
Binary SHA-256 `2d37f69ad6042fecdd35b49dc6910bb0a34ce884290887a5650f1f41eeed2377`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 10557.3 | — | — | — | 14565.784 | 4 | 5 | 0 | fail (confirmation_required) |
| L7-1 (background) | ja-JP | — | 11160.005 | — | — | — | 14100.846 | 4 | 6 | 0 | fail (confirmation_required) |
| L7-2 (background) | en-US | — | 770.497 | 6555.833 | 6701.982 | — | 64167.01 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2098.395 | 5897.496 | 6037.638 | — | 64883.851 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 642.772 | 1301.543 | 9246.506 | — | 9689.674 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 729.307 | 1388.991 | 6341.24 | — | 6795.531 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 7961.58 | 10876.121 | 11106.83 | — | 12026.198 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 8393.156 | 11246.218 | 11474.067 | — | 12246.609 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 4518.192 | 7536.9 | 7678.572 | — | 23570.611 | 6 | 6 | 12 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 4844.586 | 7182.285 | 7326.835 | — | 23130.284 | 6 | 6 | 12 | fail (effect_not_observed) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 2602.63 | 6284.242 | 14565.784 | — | — | — |
| L7-1 | ja-JP | — | — | 2583.475 | 5804.055 | 14100.846 | — | — | — |
| L7-2 | en-US | -3330.877 | -2480.487 | 2878.187 | 3308.101 | 64167.01 | 54134.151 | — | — |
| L7-2 | ja-JP | -3990.198 | -2364.833 | 3040.827 | 3212.809 | 64883.851 | 54856.015 | — | — |
| L7-3 | en-US | 9246.506 | 9660.781 | 9314.479 | 9314.479 | 9689.674 | — | 139.689 | — |
| L7-3 | ja-JP | 6341.24 | 6773.14 | 6444.179 | 6444.179 | 6795.531 | — | 221.181 | — |
| L7-4 | en-US | 11106.83 | — | 11649.113 | 11649.113 | 12026.198 | — | — | — |
| L7-4 | ja-JP | 11474.067 | — | 11820.001 | 11820.001 | 12246.609 | — | — | — |
| L7-5 | en-US | 7678.572 | — | 7975.152 | 8231.159 | 23570.611 | — | — | — |
| L7-5 | ja-JP | 7326.835 | — | 7686.225 | 7840.202 | 23130.284 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- effect_not_observed

- outside_or_unobserved_canvas_input

- step_limit
