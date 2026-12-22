# hrns desktop text v4 · background + drive · offline · vm · 2026-12-22T16:48:32.788680+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ebe485a0496da6c72191fc8a0e905acd74bb2bdb
Binary SHA-256 `ae605d36520acaece64a84ae7a965514682bb077dca8c560aca4e354d6a42a77`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1869.691 | 1879.51 | 2677.899 | — | 11844.288 | 14 | 0 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1959.705 | 1962.003 | 2132.983 | — | 11523.075 | 14 | 0 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 766.022 | 778.609 | 999.002 | — | 10363.032 | 14 | 0 | 4 | fail (decision_failed) | False | False |
| L7-2 (background) | ja-JP | — | 600.245 | 637.184 | 791.233 | — | 10323.687 | 14 | 0 | 4 | fail (decision_failed) | False | False |
| L7-3 (background) | en-US | — | 9379.567 | 9390.538 | 9657.68 | — | 10394.989 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6183.205 | 6183.663 | 6466.226 | — | 6902.871 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 785.875 | 865.667 | 1084.607 | — | 4674.118 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 624.292 | 694.847 | 947.868 | — | 4516.65 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 707.548 | 751.992 | 1059.269 | — | 6564.247 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 663.162 | 700.109 | 912.292 | — | 6185.566 | 7 | 0 | 6 | pass | True | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2677.899 | 3275.563 | 1018.385 | 1176.102 | 11844.288 | — | — | — |
| L7-1 | ja-JP | 2132.983 | 2696.778 | 969.2 | 1152.727 | 11523.075 | — | — | — |
| L7-2 | en-US | -9010.453 | -8432.251 | 983.916 | 1177.409 | 10363.032 | 353.577 | — | — |
| L7-2 | ja-JP | -9242.349 | -8693.047 | 965.977 | 1167.656 | 10323.687 | 290.105 | — | — |
| L7-3 | en-US | 9657.68 | 10367.013 | 1067.052 | 8941.563 | 10394.989 | — | 549.164 | — |
| L7-3 | ja-JP | 6466.226 | 6882.643 | 783.376 | 5756.743 | 6902.871 | — | 350.701 | — |
| L7-4 | en-US | 1084.607 | 2053.7 | 1292.534 | 1668.798 | 4674.118 | — | — | — |
| L7-4 | ja-JP | 947.868 | 1921.608 | 1308.841 | 1605.599 | 4516.65 | — | — | — |
| L7-5 | en-US | 1059.269 | 1801.111 | 1075.237 | 1414.335 | 6564.247 | — | — | 69.157 |
| L7-5 | ja-JP | 912.292 | 1500.483 | 1028.116 | 1148.99 | 6185.566 | — | — | 223.126 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed
