# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T09:19:41.345412+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3bad681b039b8aea1dab5e31dbef8dabc56457d5
Binary SHA-256 `17fdab3030d9ded8b14cb21468bea1fa93d84217ce8c5fc5f8b1782d19daf288`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 3929.446 | 1 | 1 | 0 | fail (invalid_actor_command) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 24719.225 | 2 | 2 | 0 | fail (actor_failed) |
| L7-2 (background) | en-US | — | 883.76 | 6575.089 | 6714.006 | — | 7688.922 | 3 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 4338.132 | 15283.589 | 15424.293 | — | 59294.348 | 9 | 7 | 0 | fail (actor_failed) |
| L7-3 (background) | en-US | — | 578.698 | 1237.806 | 1460.876 | — | 21601.301 | 3 | 1 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 747.162 | 1402.909 | 1625.044 | — | 28085.182 | 3 | 1 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | — | — | — | — | 26347.213 | 1 | 1 | 1 | fail (actor_failed) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 21329.052 | 1 | 1 | 1 | fail (actor_failed) |
| L7-5 (drive) | en-US | — | 16541.622 | 21004.769 | 21211.356 | — | 22153.628 | 1 | 2 | 1 | fail (unexpected_game_input) |
| L7-5 (drive) | ja-JP | — | 13832.732 | 20309.408 | 20512.751 | — | 21263.501 | 1 | 2 | 1 | fail (unexpected_game_input) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 3534.5 | 3534.5 | 3929.446 | — | — | — |
| L7-1 | ja-JP | — | — | 4897.875 | 19265.366 | 24719.225 | — | — | — |
| L7-2 | en-US | — | — | 7426.18 | 7426.18 | 7688.922 | — | — | — |
| L7-2 | ja-JP | 5377.303 | 6135.368 | 8354.21 | 22267.083 | 59294.348 | 49247.358 | — | — |
| L7-3 | en-US | 1460.876 | — | 1956.208 | 19311.529 | 21601.301 | — | -7661.96 | — |
| L7-3 | ja-JP | 1625.044 | — | 2199.8 | 25566.222 | 28085.182 | — | -4485.032 | — |
| L7-4 | en-US | — | — | 26072.038 | 26072.038 | 26347.213 | — | — | — |
| L7-4 | ja-JP | — | — | 21058.993 | 21058.993 | 21329.052 | — | — | — |
| L7-5 | en-US | 21211.356 | — | 21800.185 | 21800.185 | 22153.628 | — | — | — |
| L7-5 | ja-JP | 20512.751 | — | 20919.635 | 20919.635 | 21263.501 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_failed

- early_on

- invalid_actor_command

- unexpected_game_input

- unsupported_streaming_text
