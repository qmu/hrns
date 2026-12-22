# hrns desktop text v3 · background + drive · live · vm · 2026-12-22T06:17:01.365318+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 7526.815 | 9546.367 | 9737.266 | — | 53662.651 | 22 | 21 | 0 | fail (completion_unconfirmed) |
| L7-1 (background) | ja-JP | — | 7475.837 | 9474.565 | 9638.122 | — | 48459.779 | 22 | 21 | 0 | fail (completion_unconfirmed) |
| L7-2 (background) | en-US | — | 818.532 | 3201.797 | 3337.759 | — | 57559.771 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 1715.706 | 4113.015 | 4255.32 | — | 54398.115 | 17 | 14 | 0 | fail (unsupported_background) |
| L7-3 (background) | en-US | — | 824.238 | 1483.328 | 9361.046 | — | 9824.663 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 901.366 | 1558.42 | 6347.346 | — | 6804.235 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 5055.387 | — | — | — | 8082.825 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-4 (drive) | ja-JP | — | 4663.465 | — | — | — | 8451.615 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-5 (drive) | en-US | — | 2039.047 | — | — | — | 4459.722 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 1805.528 | 4941.887 | 5086.135 | — | 11834.239 | 3 | 4 | 6 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 9737.266 | 10572.215 | 4165.923 | 5801.658 | 53662.651 | — | — | — |
| L7-1 | ja-JP | 9638.122 | 10452.612 | 4247.122 | 5351.797 | 48459.779 | — | — | — |
| L7-2 | en-US | -6702.831 | -2688.32 | 2610.54 | 2765.174 | 57559.771 | 47519.181 | — | — |
| L7-2 | ja-JP | -5798.197 | -2515.906 | 3840.13 | 7259.426 | 54398.115 | 44344.598 | — | — |
| L7-3 | en-US | 9361.046 | 9785.323 | 9362.535 | 9362.535 | 9824.663 | — | 251.411 | — |
| L7-3 | ja-JP | 6347.346 | 6787.954 | 6244.302 | 6244.302 | 6804.235 | — | 237.911 | — |
| L7-4 | en-US | — | — | 7774.052 | 7774.052 | 8082.825 | — | — | — |
| L7-4 | ja-JP | — | — | 8144.595 | 8144.595 | 8451.615 | — | — | — |
| L7-5 | en-US | — | — | 4106.26 | 4106.26 | 4459.722 | — | — | — |
| L7-5 | ja-JP | 5086.135 | — | 5682.895 | 5840.579 | 11834.239 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- step_limit

- unsupported_background
