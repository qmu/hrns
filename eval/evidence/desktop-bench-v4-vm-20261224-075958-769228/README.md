# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T23:00:27.931529+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1238.206 | 1247.756 | 1463.896 | — | 9371.365 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1139.903 | 1142.145 | 1312.761 | — | 9882.975 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 538.471 | 576.342 | 722.958 | 10335.598 | 10349.244 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 553.614 | 593.119 | 727.785 | 10353.907 | 10368.661 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9392.855 | 9413.858 | 9846.239 | — | 10467.314 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6126.369 | 6137.517 | 6365.672 | — | 6850.386 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 605.861 | 658.634 | 873.414 | — | 3986.038 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 543.864 | 584.348 | 804.532 | — | 3939.019 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 592.628 | 626.769 | 800.795 | — | 5372.567 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 573.986 | 601.689 | 814.044 | — | 5546.549 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1463.896 | 2020.432 | 895.019 | 964.929 | 9371.365 | — | — | — |
| L7-1 | ja-JP | 1312.761 | 1872.4 | 874.312 | 1002.991 | 9882.975 | — | — | — |
| L7-2 | en-US | -9284.421 | -6787.065 | 2933.878 | 3877.751 | 10349.244 | 341.865 | — | — |
| L7-2 | ja-JP | -9288.439 | -6871.784 | 2871.756 | 3981.602 | 10368.661 | 352.437 | — | — |
| L7-3 | en-US | 9846.239 | 10453.184 | 1131.5 | 9029.575 | 10467.314 | — | 742.447 | — |
| L7-3 | ja-JP | 6365.672 | 6839.125 | 1110.872 | 1171.422 | 6850.386 | — | 249.195 | — |
| L7-4 | en-US | 873.414 | 1611.187 | 1275.467 | 1321.772 | 3986.038 | — | — | — |
| L7-4 | ja-JP | 804.532 | 1731.097 | 1281.266 | 1453.271 | 3939.019 | — | — | — |
| L7-5 | en-US | 800.795 | 1498.186 | 787.787 | 1139.512 | 5372.567 | — | — | 57.397 |
| L7-5 | ja-JP | 814.044 | 1506.578 | 844.627 | 1165.989 | 5546.549 | — | — | 87.152 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
