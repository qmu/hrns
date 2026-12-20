# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T19:02:20.110490+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 58f1ef0691a07f35fcab8aab43622e2031cbf17a
Binary SHA-256 `240776441678ffdf26f81f81acbef725dd33460fe222549a0c4d9216c0a2b17f`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 10364.849 | 13015.255 | 13173.705 | — | 64226.024 | 19 | 21 | 0 | fail (confirmation_required) |
| L7-1 (background) | ja-JP | — | 10819.494 | 13376.126 | 13522.93 | — | 61264.476 | 19 | 21 | 0 | fail (confirmation_required) |
| L7-2 (background) | en-US | — | 805.054 | 2870.298 | 3006.279 | — | 64597.091 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 4034.348 | 6343.342 | 6489.566 | — | 66915.286 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 706.641 | 1368.519 | 9306.165 | — | 9771.475 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 1095.882 | 1760.361 | 6227.148 | — | 6672.44 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 9083.537 | 11092.619 | 11319.576 | — | 12219.694 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 12809.622 | 14990.724 | 15200.91 | — | 16124.046 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 4902.07 | 6969.217 | 7106.611 | — | 19400.562 | 5 | 6 | 10 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 5806.805 | 7964.162 | 8104.792 | — | 22929.811 | 6 | 6 | 12 | fail (effect_not_observed) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 13173.705 | 14099.47 | 5519.736 | 6636.734 | 64226.024 | — | — | — |
| L7-1 | ja-JP | 13522.93 | 14554.59 | 5015.138 | 6545.178 | 61264.476 | — | — | — |
| L7-2 | en-US | -6999.661 | -2501.969 | 3033.125 | 3316.484 | 64597.091 | 54591.151 | — | — |
| L7-2 | ja-JP | -3534.972 | -2675.84 | 3077.096 | 3654.1 | 66915.286 | 56890.748 | — | — |
| L7-3 | en-US | 9306.165 | 9752.266 | 9447.424 | 9447.424 | 9771.475 | — | 191.045 | — |
| L7-3 | ja-JP | 6227.148 | 6648.731 | 6306.119 | 6306.119 | 6672.44 | — | 113.508 | — |
| L7-4 | en-US | 11319.576 | — | 11882.925 | 11882.925 | 12219.694 | — | — | — |
| L7-4 | ja-JP | 15200.91 | — | 15734.196 | 15734.196 | 16124.046 | — | — | — |
| L7-5 | en-US | 7106.611 | — | 5569.504 | 7888.37 | 19400.562 | — | — | — |
| L7-5 | ja-JP | 8104.792 | — | 7708.371 | 8654.075 | 22929.811 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- effect_not_observed

- outside_or_unobserved_canvas_input

- step_limit
