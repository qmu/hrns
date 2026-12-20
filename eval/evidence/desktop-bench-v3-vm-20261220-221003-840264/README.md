# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T13:12:59.212000+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 8cb539f317110c3f9bec4f84940d08e2139265f2
Binary SHA-256 `08587f0d51ec79094a13f5ccb242cc6b0b9b6a67931cf94fc9af594a0cc6bec8`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 2516.05 | 1 | 1 | 0 | fail (invalid_actor_command) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 4017.123 | 2 | 2 | 0 | fail (invalid_actor_command) |
| L7-2 (background) | en-US | — | 932.19 | 2283.013 | 2425.069 | — | 3494.42 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 1866.019 | 4362.915 | 4500.69 | — | 5335.525 | 3 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 582.063 | 1237.713 | 1464.797 | — | 11564.943 | 7 | 4 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 657.313 | 1317.648 | 1543.908 | — | 7605.752 | 6 | 3 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | — | — | — | — | 2803.584 | 1 | 1 | 1 | fail (invalid_actor_command) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 3018.57 | 1 | 1 | 1 | fail (invalid_actor_command) |
| L7-5 (drive) | en-US | — | 2357.105 | 3818.159 | 4027.573 | — | 4796.452 | 1 | 2 | 1 | fail (unexpected_game_input) |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 2820.692 | 1 | 1 | 1 | fail (invalid_actor_command) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 2028.096 | 2028.096 | 2516.05 | — | — | — |
| L7-1 | ja-JP | — | — | 1175.448 | 2523.521 | 4017.123 | — | — | — |
| L7-2 | en-US | — | — | 2965.272 | 2965.272 | 3494.42 | — | — | — |
| L7-2 | ja-JP | — | — | 4369.504 | 4369.504 | 5335.525 | — | — | — |
| L7-3 | en-US | 1464.797 | — | 2105.016 | 2703.459 | 11564.943 | — | -7641.389 | — |
| L7-3 | ja-JP | 1543.908 | — | 1815.36 | 2163.221 | 7605.752 | — | -4559.971 | — |
| L7-4 | en-US | — | — | 2514.714 | 2514.714 | 2803.584 | — | — | — |
| L7-4 | ja-JP | — | — | 2708.05 | 2708.05 | 3018.57 | — | — | — |
| L7-5 | en-US | 4027.573 | — | 4449.243 | 4449.243 | 4796.452 | — | — | — |
| L7-5 | ja-JP | — | — | 2560.427 | 2560.427 | 2820.692 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- early_on

- invalid_actor_command

- unexpected_game_input

- unsupported_streaming_text
