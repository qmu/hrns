# hrns desktop text v3 · background + drive · offline · vm · 2026-12-19T23:33:33.299373+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5fa2a2004aa164cc1d4a390c9f9cefc842999bd0
Binary SHA-256 `459b3f2e1021e7b2387035ee63497c355d0b765b65289030f62c6997901c7cab`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1265.73 | 1273.136 | 1984.659 | — | 10249.335 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1579.147 | 1581.048 | 1720.85 | — | 8966.679 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 532.428 | 559.012 | 698.677 | 10236.832 | 10252.211 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 481.241 | 500.097 | 646.107 | 10308.656 | 10320.867 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9453.5 | 9463.442 | 9685.526 | — | 10446.401 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6111.27 | 6120.011 | 6343.642 | — | 6826.12 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 502.314 | 550.364 | 781.013 | — | 1460.335 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 457.841 | 500.965 | 687.113 | — | 1516.191 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 554.779 | 593.781 | 733.899 | — | 5293.571 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 537.111 | 573.811 | 712.552 | — | 5237.569 | 12 | 0 | 14 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1984.659 | 2577.248 | 871.248 | 1066.872 | 10249.335 | — | — | — |
| L7-1 | ja-JP | 1720.85 | 2277.971 | 805.14 | 872.106 | 8966.679 | — | — | — |
| L7-2 | en-US | -9304.552 | -8774.913 | 908.472 | 1126.258 | 10252.211 | 248.982 | — | — |
| L7-2 | ja-JP | -9402.272 | -8856.906 | 924.152 | 1116.77 | 10320.867 | 272.488 | — | — |
| L7-3 | en-US | 9685.526 | 10436.309 | 1102.869 | 1145.3 | 10446.401 | — | 565.919 | — |
| L7-3 | ja-JP | 6343.642 | 6816.304 | 1097.602 | 1155.963 | 6826.12 | — | 237.161 | — |
| L7-4 | en-US | 781.013 | — | 1170.022 | 1170.022 | 1460.335 | — | — | — |
| L7-4 | ja-JP | 687.113 | — | 1260.892 | 1260.892 | 1516.191 | — | — | — |
| L7-5 | en-US | 733.899 | 1419.7 | 777.028 | 1064.535 | 5293.571 | — | — | 68.508 |
| L7-5 | ja-JP | 712.552 | 1261.805 | 918.672 | 946.036 | 5237.569 | — | — | 54.236 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
