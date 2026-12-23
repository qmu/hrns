# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T21:51:10.028191+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1293.161 | 1301.332 | 1477.926 | — | 9673.988 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1901.557 | 1903.603 | 2064.231 | — | 9361.38 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 532.274 | 593.69 | 742.559 | 10441.538 | 10455.669 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 586.617 | 626.822 | 770.479 | 10411.274 | 10424.762 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9336.665 | 9337.134 | 9639.992 | — | 10285.82 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6167.22 | 6182.897 | 6455.437 | — | 6942.353 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 544.388 | 677.499 | 875.799 | — | 3874.747 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 615.019 | 675.718 | 870.678 | — | 4283.49 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 677.043 | 719.483 | 892.73 | — | 5940.105 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 505.584 | 533.106 | 761.619 | — | 5796.16 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1477.926 | 2052.355 | 881.321 | 1013.111 | 9673.988 | — | — | — |
| L7-1 | ja-JP | 2064.231 | 2734.336 | 786.481 | 865.59 | 9361.38 | — | — | — |
| L7-2 | en-US | -9284.38 | -6904.504 | 2870.274 | 3957.514 | 10455.669 | 428.73 | — | — |
| L7-2 | ja-JP | -9245.963 | -6942.554 | 2780.597 | 4085.713 | 10424.762 | 408.32 | — | — |
| L7-3 | en-US | 9639.992 | 10271.606 | 1008.901 | 8956.175 | 10285.82 | — | 533.341 | — |
| L7-3 | ja-JP | 6455.437 | 6930.915 | 1104.246 | 1162.61 | 6942.353 | — | 338.273 | — |
| L7-4 | en-US | 875.799 | 1807.115 | 1134.057 | 1531.956 | 3874.747 | — | — | — |
| L7-4 | ja-JP | 870.678 | 1809.615 | 1348.351 | 1516.941 | 4283.49 | — | — | — |
| L7-5 | en-US | 892.73 | 1580.447 | 953.699 | 1148.482 | 5940.105 | — | — | 50.166 |
| L7-5 | ja-JP | 761.619 | 1277.262 | 949.589 | 1087.928 | 5796.16 | — | — | 84.965 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
