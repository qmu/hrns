# hrns desktop text v4 · background + drive · offline · vm · 2026-12-22T17:00:48.691795+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision cd6329efcd8af6a4f9fcfa885013bc8d14f501f9
Binary SHA-256 `30f4c622d7916738afe4239f41b5971b626b13d46dfc7bf2d723525c27e5cb5d`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1598.332 | 1599.022 | 2430.365 | — | 10651.779 | 14 | 0 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1865.617 | 1867.834 | 2022.554 | — | 9723.043 | 14 | 0 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 490.179 | 504.371 | 647.91 | 10324.95 | 10339.246 | 9 | 1 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 481.336 | 496.33 | 639.673 | 10457.494 | 10474.496 | 9 | 1 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9266.034 | 9275.789 | 9540.303 | — | 9962.363 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6224.344 | 6234.674 | 6504.697 | — | 6936.016 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 614.011 | 667.543 | 865.72 | — | 3995.305 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 552.747 | 605.333 | 814.895 | — | 3602.906 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 525.946 | 558.13 | 751.104 | — | 5576.85 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 555.585 | 592.311 | 761.611 | — | 5859.939 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2430.365 | 3018.386 | 902.2 | 1083.024 | 10651.779 | — | — | — |
| L7-1 | ja-JP | 2022.554 | 2540.642 | 840.196 | 941.238 | 9723.043 | — | — | — |
| L7-2 | en-US | -9379.84 | -6918.687 | 2850.287 | 4079.845 | 10339.246 | 311.496 | — | — |
| L7-2 | ja-JP | -9389.356 | -6888.413 | 2874.61 | 4039.405 | 10474.496 | 445.467 | — | — |
| L7-3 | en-US | 9540.303 | 9949.111 | 754.671 | 8843.996 | 9962.363 | — | 431.997 | — |
| L7-3 | ja-JP | 6504.697 | 6917.396 | 763.305 | 5875.956 | 6936.016 | — | 398.795 | — |
| L7-4 | en-US | 865.72 | 1615.403 | 1259.361 | 1283.168 | 3995.305 | — | — | — |
| L7-4 | ja-JP | 814.895 | 1563.126 | 1114.137 | 1281.75 | 3602.906 | — | — | — |
| L7-5 | en-US | 751.104 | 1275.783 | 901.847 | 1051.166 | 5576.85 | — | — | 71.169 |
| L7-5 | ja-JP | 761.611 | 1517.108 | 937.294 | 1197.531 | 5859.939 | — | — | 57.147 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
