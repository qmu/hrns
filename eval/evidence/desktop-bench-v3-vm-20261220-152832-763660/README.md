# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T06:31:18.948949+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0c60d1cb8e82f4beb709f10f2484e2715324adc7
Binary SHA-256 `882ca3dc938d91ccd0871d2da8273d409f571ec36d6837cda11f909b259422aa`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 16138.681 | 1 | 1 | 0 | fail (actor_timeout) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 24507.885 | 2 | 2 | 0 | fail (actor_timeout) |
| L7-2 (background) | en-US | — | 610.26 | 3800.115 | 3943.246 | — | 4879.058 | 3 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 3839.569 | 6393.155 | 6530.807 | — | 7374.592 | 3 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 646.147 | — | — | — | 658.408 | 1 | 0 | 0 | fail (confirmation_required) |
| L7-3 (background) | ja-JP | — | 626.886 | — | — | — | 638.167 | 1 | 0 | 0 | fail (confirmation_required) |
| L7-4 (drive) | en-US | — | — | — | — | — | 15783.043 | 1 | 1 | 1 | fail (actor_timeout) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 15838.157 | 1 | 1 | 1 | fail (actor_timeout) |
| L7-5 (drive) | en-US | — | 3977.521 | 7492.441 | 7666.715 | — | 33602.976 | 6 | 6 | 9 | fail (unexpected_game_input) |
| L7-5 (drive) | ja-JP | — | 14677.727 | 19709.823 | 19928.449 | — | 20691.504 | 1 | 2 | 1 | fail (unexpected_game_input) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 15585.365 | 15585.365 | 16138.681 | — | — | — |
| L7-1 | ja-JP | — | — | 8722.062 | 15421.073 | 24507.885 | — | — | — |
| L7-2 | en-US | — | — | 4620.174 | 4620.174 | 4879.058 | — | — | — |
| L7-2 | ja-JP | — | — | 7116.306 | 7116.306 | 7374.592 | — | — | — |
| L7-3 | en-US | — | — | 360.735 | 360.735 | 658.408 | — | — | — |
| L7-3 | ja-JP | — | — | 304.356 | 304.356 | 638.167 | — | — | — |
| L7-4 | en-US | — | — | 15480.485 | 15480.485 | 15783.043 | — | — | — |
| L7-4 | ja-JP | — | — | 15566.888 | 15566.888 | 15838.157 | — | — | — |
| L7-5 | en-US | 7666.715 | — | 8355.965 | 16867.157 | 33602.976 | — | — | — |
| L7-5 | ja-JP | 19928.449 | — | 20256.454 | 20256.454 | 20691.504 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_timeout

- confirmation_required

- unexpected_game_input

- unsupported_streaming_text
