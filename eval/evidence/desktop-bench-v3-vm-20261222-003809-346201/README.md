# hrns desktop text v3 · background + drive · live · vm · 2026-12-21T15:41:03.664951+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ad66688d203cab4c54e04e7c32ff7942fc1b5069
Binary SHA-256 `71cf244007bfa1fc93fb78c161c2963b049356d53eb21e3142c00d0065afc6f7`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 12197.388 | 18509.433 | 18698.633 | — | 29551.068 | 8 | 9 | 0 | fail (invalid_target) |
| L7-1 (background) | ja-JP | — | 10388.127 | 13360.32 | 13674.386 | — | 81260.345 | 23 | 22 | 0 | fail (completion_unconfirmed) |
| L7-2 (background) | en-US | — | 964.809 | 3670.227 | 3811.228 | — | 71208.549 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2621.772 | 5493.869 | 5647.71 | — | 72485.936 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 638.7 | 1294.252 | 9229.71 | — | 9688.715 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 730.965 | 1390.278 | 6430.757 | — | 6879.45 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 7911.876 | 10978.74 | 11187.519 | — | 12101.15 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 7711.901 | 10429.937 | 10652.861 | — | 11417.475 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 7641.714 | 11148.502 | 11287.106 | — | 24650.403 | 6 | 6 | 12 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 4573.746 | 7203.21 | 7344.923 | — | 23027.285 | 5 | 6 | 10 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 18698.633 | 19645.421 | 3397.141 | 9989.384 | 29551.068 | — | — | — |
| L7-1 | ja-JP | 13674.386 | 14523.806 | 6558.926 | 8289.421 | 81260.345 | — | — | — |
| L7-2 | en-US | -6205.907 | -2656.42 | 3286.509 | 3674.424 | 71208.549 | 61191.414 | — | — |
| L7-2 | ja-JP | -4387.002 | -2662.866 | 3373.237 | 3789.634 | 72485.936 | 62451.224 | — | — |
| L7-3 | en-US | 9229.71 | 9653.356 | 9335.051 | 9335.051 | 9688.715 | — | 113.129 | — |
| L7-3 | ja-JP | 6430.757 | 6860.697 | 6486.059 | 6486.059 | 6879.45 | — | 308.61 | — |
| L7-4 | en-US | 11187.519 | — | 11772.028 | 11772.028 | 12101.15 | — | — | — |
| L7-4 | ja-JP | 10652.861 | — | 11036.78 | 11036.78 | 11417.475 | — | — | — |
| L7-5 | en-US | 11287.106 | — | 6258.36 | 11906.86 | 24650.403 | — | — | — |
| L7-5 | ja-JP | 7344.923 | — | 8388.125 | 8731.341 | 23027.285 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- effect_not_observed

- invalid_target

- outside_or_unobserved_canvas_input

- step_limit
