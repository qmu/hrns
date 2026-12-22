# hrns desktop text v3 · background + drive · live · vm · 2026-12-22T06:22:28.018988+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 10088.307 | 13206.999 | 13382.726 | — | 28741.834 | 9 | 9 | 0 | fail (blocked_external) |
| L7-1 (background) | ja-JP | — | 9735.344 | 12955.708 | 13143.297 | — | 77807.852 | 23 | 22 | 0 | fail (completion_unconfirmed) |
| L7-2 (background) | en-US | — | 792.756 | 2626.688 | 2765.916 | — | 66921.824 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 1905.447 | 3896.12 | 4032.797 | — | 63912.075 | 21 | 18 | 0 | fail (unsupported_background) |
| L7-3 (background) | en-US | — | 699.23 | 1355.762 | 9334.749 | — | 9869.682 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 662.828 | 1326.784 | 6433.723 | — | 6900.486 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 5637.712 | 8419.185 | 8679.692 | — | 9652.503 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 6263.363 | 8793.722 | 9077.188 | — | 10052.819 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 4057.476 | 6690.293 | 6866.479 | — | 20388.213 | 5 | 6 | 10 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 4833.607 | 8137.375 | 8286.432 | — | 26978.902 | 6 | 6 | 12 | fail (effect_not_observed) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 13382.726 | 14370.539 | 2587.18 | 7673.1 | 28741.834 | — | — | — |
| L7-1 | ja-JP | 13143.297 | 13935.236 | 5875.707 | 9944.477 | 77807.852 | — | — | — |
| L7-2 | en-US | -7245.349 | -2766.259 | 3076.585 | 3545.103 | 66921.824 | 56910.559 | — | — |
| L7-2 | ja-JP | -5979.491 | -2613.716 | 3264.079 | 6918.746 | 63912.075 | 53899.787 | — | — |
| L7-3 | en-US | 9334.749 | 9749.508 | 9369.962 | 9369.962 | 9869.682 | — | 215.3 | — |
| L7-3 | ja-JP | 6433.723 | 6852.443 | 6508.31 | 6508.31 | 6900.486 | — | 311.471 | — |
| L7-4 | en-US | 8679.692 | — | 9309.405 | 9309.405 | 9652.503 | — | — | — |
| L7-4 | ja-JP | 9077.188 | — | 9671.411 | 9671.411 | 10052.819 | — | — | — |
| L7-5 | en-US | 6866.479 | — | 6494.984 | 7455.166 | 20388.213 | — | — | — |
| L7-5 | ja-JP | 8286.432 | — | 8826.307 | 10184.727 | 26978.902 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- confirmation_required

- effect_not_observed

- outside_or_unobserved_canvas_input

- step_limit

- unsupported_background
