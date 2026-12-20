# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T01:58:55.822230+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fceb26dc2f93e6dbede031160f50d348a704de6
Binary SHA-256 `b765213522e74a8e8a6d83da1fcf0f23a095fd3aa36e9425ff506a6365e1be2c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1366.908 | 1373.455 | 2081.953 | — | 9813.042 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1723.479 | 1725.567 | 1867.894 | — | 9704.341 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 480.028 | 494.842 | 630.374 | 10251.194 | 10261.463 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 483.64 | 498.224 | 635.604 | 10268.322 | 10279.532 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9322.394 | 9331.621 | 9552.287 | — | 10033.351 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6105.692 | 6117.651 | 6340.11 | — | 6806.967 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | — | — | — | — | 463.994 | 1 | 0 | 1 | fail (unsupported_covered_window) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 451.76 | 1 | 0 | 1 | fail (unsupported_covered_window) |
| L7-5 (drive) | en-US | — | 484.244 | 512.931 | 666.329 | — | 5398.19 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 518.246 | 551.382 | 711.042 | — | 5271.518 | 12 | 0 | 12 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2081.953 | 2692.22 | 828.749 | 1007.205 | 9813.042 | — | — | — |
| L7-1 | ja-JP | 1867.894 | 2509.675 | 815.036 | 1040.54 | 9704.341 | — | — | — |
| L7-2 | en-US | -9370.484 | -8673.725 | 932.702 | 1135.602 | 10261.463 | 260.605 | — | — |
| L7-2 | ja-JP | -9395.749 | -8832.657 | 918.172 | 1128.947 | 10279.532 | 248.179 | — | — |
| L7-3 | en-US | 9552.287 | 10022.457 | 1088.262 | 1152.275 | 10033.351 | — | 438.352 | — |
| L7-3 | ja-JP | 6340.11 | 6796.068 | 1099.701 | 1165.782 | 6806.967 | — | 231.147 | — |
| L7-4 | en-US | — | — | 198.018 | 198.018 | 463.994 | — | — | — |
| L7-4 | ja-JP | — | — | 184.928 | 184.928 | 451.76 | — | — | — |
| L7-5 | en-US | 666.329 | 1204.093 | 936.817 | 950.382 | 5398.19 | — | — | 69.526 |
| L7-5 | ja-JP | 711.042 | 1414.408 | 784.826 | 1092.823 | 5271.518 | — | — | 52.715 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_covered_window
