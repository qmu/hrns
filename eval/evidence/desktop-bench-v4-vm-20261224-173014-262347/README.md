# hrns desktop text v4 · background + drive · offline · vm · 2026-12-24T08:30:45.849225+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1437.044 | 1445.325 | 1634.386 | — | 9890.476 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 3336.032 | 3338.364 | 3501.621 | — | 11335.239 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 576.843 | 621.003 | 810.239 | 10322.7 | 10336.233 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 483.041 | 517.223 | 652.648 | 10345.49 | 10357.602 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9324.63 | 9337.451 | 9603.009 | — | 10342.136 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6144.594 | 6156.455 | 6377.641 | — | 6874.158 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 572.131 | 621.974 | 826.854 | — | 3710.373 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 565.547 | 626.167 | 852.547 | — | 4285.949 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 608.865 | 643.059 | 815.458 | — | 5837.431 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 649.783 | 677.023 | 889.443 | — | 6378.513 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1634.386 | 2149.408 | 888.683 | 1001.189 | 9890.476 | — | — | — |
| L7-1 | ja-JP | 3501.621 | 4042.248 | 869.877 | 1021.003 | 11335.239 | — | — | — |
| L7-2 | en-US | -9242.852 | -6928.912 | 2804.374 | 4001.536 | 10336.233 | 283.142 | — | — |
| L7-2 | ja-JP | -9379.251 | -6922.55 | 2840.341 | 4059.268 | 10357.602 | 325.703 | — | — |
| L7-3 | en-US | 9603.009 | 10329.471 | 1080.037 | 8940.151 | 10342.136 | — | 490.837 | — |
| L7-3 | ja-JP | 6377.641 | 6862.235 | 1118.389 | 1151.742 | 6874.158 | — | 254.011 | — |
| L7-4 | en-US | 826.854 | 1562.595 | 1176.597 | 1280.67 | 3710.373 | — | — | — |
| L7-4 | ja-JP | 852.547 | 1759.196 | 1371.689 | 1482.446 | 4285.949 | — | — | — |
| L7-5 | en-US | 815.458 | 1340.812 | 986.379 | 1086.667 | 5837.431 | — | — | 66.314 |
| L7-5 | ja-JP | 889.443 | 1615.987 | 1026.355 | 1269.356 | 6378.513 | — | — | 65.116 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
