# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T20:50:15.701339+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1592.857 | 1600.673 | 1805.207 | — | 9863.129 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1910.477 | 1912.491 | 2085.942 | — | 9519.272 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 505.442 | 545.525 | 690.915 | 10371.54 | 10385.508 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 541.277 | 586.37 | 746.799 | 10397.543 | 10409.42 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9367.754 | 9389.433 | 9681.455 | — | 10463.809 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6157.164 | 6171.104 | 6396.606 | — | 6886.659 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 541.205 | 602.713 | 849.285 | — | 3939.234 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 516.134 | 575.716 | 788.372 | — | 3764.002 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 559.346 | 597.459 | 761.663 | — | 5244.401 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 551.168 | 598.414 | 757.186 | — | 5078.331 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1805.207 | 2361.32 | 870.656 | 1056.84 | 9863.129 | — | — | — |
| L7-1 | ja-JP | 2085.942 | 2619.207 | 838.293 | 880.944 | 9519.272 | — | — | — |
| L7-2 | en-US | -9331.278 | -6886.401 | 2872.31 | 3959.119 | 10385.508 | 363.315 | — | — |
| L7-2 | ja-JP | -9273.679 | -6779.793 | 2942.625 | 3847.657 | 10409.42 | 388.942 | — | — |
| L7-3 | en-US | 9681.455 | 10443.672 | 1144.447 | 9011.2 | 10463.809 | — | 557.142 | — |
| L7-3 | ja-JP | 6396.606 | 6876.383 | 1114.347 | 1181.261 | 6886.659 | — | 281.948 | — |
| L7-4 | en-US | 849.285 | 1751.554 | 1273.286 | 1481.762 | 3939.234 | — | — | — |
| L7-4 | ja-JP | 788.372 | 1530.417 | 1274.345 | 1283.888 | 3764.002 | — | — | — |
| L7-5 | en-US | 761.663 | 1280.011 | 923.099 | 940.661 | 5244.401 | — | — | 60.725 |
| L7-5 | ja-JP | 757.186 | 1273.401 | 777.413 | 957.831 | 5078.331 | — | — | 80.31 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
