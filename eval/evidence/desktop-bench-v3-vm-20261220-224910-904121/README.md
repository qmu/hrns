# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T13:51:56.009882+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbaf34ca0ebae6b81988507fc3a1ca7b1fac1c21
Binary SHA-256 `0c5afb4ff7828ecad9b366651c0e55bc6cafb78aa5c2ba132f9fb030e8744f3f`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 10972.582 | 4 | 5 | 0 | fail (target_denied) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 4251.542 | 1 | 2 | 0 | fail (invalid_actor_command) |
| L7-2 (background) | en-US | — | 712.679 | 1878.429 | 2012.559 | — | 2778.098 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 3209.416 | 4483.778 | 4612.975 | — | 5418.644 | 3 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 893.253 | 1551.588 | 1779.737 | — | 16892.374 | 10 | 7 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 706.188 | 1368.512 | 1592.868 | — | 8544.553 | 6 | 3 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | 2532.783 | 3743.003 | 3950.505 | — | 4828.934 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 5112.052 | 6260.201 | 6478.558 | — | 7382.649 | 1 | 3 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 3801.98 | 4733.429 | 4872.284 | — | 16144.861 | 6 | 8 | 9 | fail (effect_not_observed) |
| L7-5 (drive) | ja-JP | — | 2359.553 | 3510.881 | 3652.913 | — | 10466.795 | 3 | 5 | 4 | fail (unexpected_game_input) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 2096.961 | 4231.711 | 10972.582 | — | — | — |
| L7-1 | ja-JP | — | — | 3589.22 | 3589.22 | 4251.542 | — | — | — |
| L7-2 | en-US | — | — | 2489.379 | 2489.379 | 2778.098 | — | — | — |
| L7-2 | ja-JP | — | — | 5127.211 | 5127.211 | 5418.644 | — | — | — |
| L7-3 | en-US | 1779.737 | 2532.239 | 2122.833 | 3902.131 | 16892.374 | — | -7342.177 | — |
| L7-3 | ja-JP | 1592.868 | — | 1865.926 | 2465.099 | 8544.553 | — | -4515.748 | — |
| L7-4 | en-US | 3950.505 | — | 4557.202 | 4557.202 | 4828.934 | — | — | — |
| L7-4 | ja-JP | 6478.558 | — | 7102.071 | 7102.071 | 7382.649 | — | — | — |
| L7-5 | en-US | 4872.284 | — | 5690.04 | 5729.664 | 16144.861 | — | — | — |
| L7-5 | ja-JP | 3652.913 | — | 4879.593 | 5310.687 | 10466.795 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- early_on

- effect_not_observed

- invalid_actor_command

- outside_or_unobserved_canvas_input

- target_denied

- unexpected_game_input

- unsupported_streaming_text
