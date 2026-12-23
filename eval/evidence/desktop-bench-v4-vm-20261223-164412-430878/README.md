# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T07:44:40.322237+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 564af4188cb1c7bb6e13a915225f80fcf598f80d
Binary SHA-256 `09123df292f08a8a563d27ebacfa6211ad5b906cdf9255b236a040c93ede9cca`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1330.184 | 1337.686 | 1558.13 | — | 11042.966 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1259.011 | 1259.614 | 1438.787 | — | 9048.638 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 619.609 | 661.396 | 806.664 | 10380.701 | 10399.207 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 561.396 | 609.194 | 790.784 | 10413.198 | 10425.734 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9247.224 | 9260.329 | 9537.873 | — | 9976.152 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6193.653 | 6206.513 | 6469.258 | — | 6902.289 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 729.041 | 807.253 | 1006.647 | — | 4224.891 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 569.805 | 608.486 | 811.519 | — | 3949.469 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 557.559 | 597.778 | 845.361 | — | 5378.423 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 572.113 | 603.642 | 830.116 | — | 6176.411 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1558.13 | 2146.964 | 935.086 | 1129.239 | 11042.966 | — | — | — |
| L7-1 | ja-JP | 1438.787 | 1975.079 | 860.058 | 922.191 | 9048.638 | — | — | — |
| L7-2 | en-US | -9247.764 | -6900.218 | 2809.801 | 3922.694 | 10399.207 | 344.779 | — | — |
| L7-2 | ja-JP | -9253.466 | -6916.322 | 2825.665 | 4018.899 | 10425.734 | 381.484 | — | — |
| L7-3 | en-US | 9537.873 | 9963.377 | 799.834 | 8809.095 | 9976.152 | — | 431.256 | — |
| L7-3 | ja-JP | 6469.258 | 6888.786 | 758.815 | 5852.9 | 6902.289 | — | 365.115 | — |
| L7-4 | en-US | 1006.647 | 1763.857 | 1315.116 | 1462.671 | 4224.891 | — | — | — |
| L7-4 | ja-JP | 811.519 | 1724.797 | 1112.558 | 1450.273 | 3949.469 | — | — | — |
| L7-5 | en-US | 845.361 | 1360.189 | 831.803 | 1034.281 | 5378.423 | — | — | 57.57 |
| L7-5 | ja-JP | 830.116 | 1358.902 | 1028.887 | 1114.013 | 6176.411 | — | — | 63.007 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
