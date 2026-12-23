# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T16:26:08.801162+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1592.464 | 1600.556 | 1777.606 | — | 10072.349 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1963.436 | 1966.059 | 2137.39 | — | 10048.088 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 573.309 | 612.481 | 753.441 | 10424.126 | 10436.499 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 518.055 | 568.127 | 743.709 | 10429.848 | 10448.417 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9214.795 | 9227.481 | 9499.586 | — | 9979.835 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6314.862 | 6327.493 | 6598.744 | — | 7245.755 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 493.596 | 545.481 | 745.773 | — | 3693.854 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 533.076 | 601.465 | 818.606 | — | 3976.187 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 538.115 | 574.135 | 728.932 | — | 5254.847 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 543.044 | 569.339 | 762.16 | — | 5844.031 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1777.606 | 2339.999 | 898.578 | 968.022 | 10072.349 | — | — | — |
| L7-1 | ja-JP | 2137.39 | 2680.598 | 888.678 | 950.174 | 10048.088 | — | — | — |
| L7-2 | en-US | -9252.692 | -6864.478 | 2816.928 | 3986.972 | 10436.499 | 430.366 | — | — |
| L7-2 | ja-JP | -9290.372 | -6946.434 | 2807.401 | 4021.041 | 10448.417 | 414.336 | — | — |
| L7-3 | en-US | 9499.586 | 9965.19 | 816.083 | 8838.637 | 9979.835 | — | 393.069 | — |
| L7-3 | ja-JP | 6598.744 | 7231.6 | 984.968 | 5940.775 | 7245.755 | — | 487.419 | — |
| L7-4 | en-US | 745.773 | 1479.283 | 1134.599 | 1225.01 | 3693.854 | — | — | — |
| L7-4 | ja-JP | 818.606 | 1563.284 | 1298.733 | 1333.456 | 3976.187 | — | — | — |
| L7-5 | en-US | 728.932 | 1410.319 | 763.408 | 1082.75 | 5254.847 | — | — | 59.323 |
| L7-5 | ja-JP | 762.16 | 1435.853 | 996.524 | 1116.606 | 5844.031 | — | — | 77.402 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
