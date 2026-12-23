# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T06:33:58.154590+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1914.258 | 1924.664 | 2103.128 | — | 10670.664 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1831.371 | 1834.078 | 2005.113 | — | 10183.217 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 605.815 | 643.343 | 841.624 | 10351.016 | 10365.386 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 550.316 | 587.376 | 742.52 | 10391.36 | 10405.025 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9296.504 | 9311.683 | 9761.521 | — | 10497.965 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6327.254 | 6345.278 | 6625.492 | — | 7373.631 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 618.595 | 684.704 | 889.597 | — | 3930.168 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 574.243 | 707.524 | 900.652 | — | 4006.081 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 561.053 | 594.867 | 788.706 | — | 6339.95 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 649.334 | 706.438 | 926.789 | — | 5967.553 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2103.128 | 2744.82 | 937.117 | 1077.15 | 10670.664 | — | — | — |
| L7-1 | ja-JP | 2005.113 | 2550.514 | 882.45 | 989.675 | 10183.217 | — | — | — |
| L7-2 | en-US | -9180.097 | -6919.515 | 2805.413 | 4061.162 | 10365.386 | 343.665 | — | — |
| L7-2 | ja-JP | -9306.718 | -6979.155 | 2786.035 | 4056.981 | 10405.025 | 355.787 | — | — |
| L7-3 | en-US | 9761.521 | 10482.5 | 1260.292 | 8869.209 | 10497.965 | — | 658.502 | — |
| L7-3 | ja-JP | 6625.492 | 7357.988 | 1115.215 | 5936.82 | 7373.631 | — | 507.149 | — |
| L7-4 | en-US | 889.597 | 1646.286 | 1339.535 | 1358.019 | 3930.168 | — | — | — |
| L7-4 | ja-JP | 900.652 | 1855.997 | 1189.636 | 1572.113 | 4006.081 | — | — | — |
| L7-5 | en-US | 788.706 | 1555.093 | 966.338 | 1241.228 | 6339.95 | — | — | 55.243 |
| L7-5 | ja-JP | 926.789 | 1489.446 | 957.488 | 1116.13 | 5967.553 | — | — | 72.624 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
