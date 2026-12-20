# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T12:39:13.645847+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 11c2386358b23078b8820d41f4353c250aac97e9
Binary SHA-256 `86910dce88295620ba9334dcd503bc93506c7647b9983176e6905c049fc4f7b6`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 1731.111 | 1 | 1 | 0 | fail (app_not_bound) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 1829.015 | 1 | 1 | 0 | fail (invalid_actor_command) |
| L7-2 (background) | en-US | — | 1111.953 | 2156.81 | 2301.945 | — | 3079.616 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 1469.599 | 3118.863 | 3241.664 | — | 4096.555 | 2 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 594.115 | 1250.23 | 1472.703 | — | 13146.122 | 9 | 5 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 574.521 | 1233.499 | 1459.398 | — | 8829.575 | 6 | 3 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | 2142.958 | 3178.138 | 3368.739 | — | 4254.951 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 2657.94 | 1 | 1 | 1 | fail (invalid_actor_command) |
| L7-5 (drive) | en-US | — | 2910.183 | 3677.075 | 3842.763 | — | 10350.685 | 5 | 5 | 7 | fail (unexpected_game_input) |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 2976.544 | 2 | 2 | 2 | fail (invalid_actor_command) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 1308.471 | 1308.471 | 1731.111 | — | — | — |
| L7-1 | ja-JP | — | — | 1499.804 | 1499.804 | 1829.015 | — | — | — |
| L7-2 | en-US | — | — | 2617.548 | 2617.548 | 3079.616 | — | — | — |
| L7-2 | ja-JP | — | — | 3717.74 | 3717.74 | 4096.555 | — | — | — |
| L7-3 | en-US | 1472.703 | — | 2079.99 | 2321.228 | 13146.122 | — | -7637.79 | — |
| L7-3 | ja-JP | 1459.398 | — | 1855.109 | 2437.991 | 8829.575 | — | -4643.745 | — |
| L7-4 | en-US | 3368.739 | — | 3976.998 | 3976.998 | 4254.951 | — | — | — |
| L7-4 | ja-JP | — | — | 2345.212 | 2345.212 | 2657.94 | — | — | — |
| L7-5 | en-US | 3842.763 | — | 3445.511 | 4367.116 | 10350.685 | — | — | — |
| L7-5 | ja-JP | — | — | 1231.919 | 1450.427 | 2976.544 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- early_on

- invalid_actor_command

- outside_or_unobserved_canvas_input

- unexpected_game_input

- unsupported_streaming_text
