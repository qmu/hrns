# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T09:18:44.146959+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1995.671 | 2006.304 | 2209.142 | — | 13358.408 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1627.384 | 1629.908 | 1818.694 | — | 12082.887 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 1005.905 | 1101.409 | 1336.77 | 10542.829 | 10569.652 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 1103.428 | 1169.62 | 1339.413 | 10637.784 | 10776.98 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9302.413 | 9317.081 | 9621.375 | — | 10383.753 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6238.212 | 6254.669 | 6530.41 | — | 6970.183 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 526.274 | 593.313 | 802.864 | — | 4216.175 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 626.328 | 688.039 | 906.344 | — | 4110.77 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 613.459 | 654.839 | 915.071 | — | 6137.587 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 968.948 | 999.623 | 1197.648 | — | 6040.093 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2209.142 | 2909.858 | 1140.051 | 1304.682 | 13358.408 | — | — | — |
| L7-1 | ja-JP | 1818.694 | 2491.633 | 1043.427 | 1268.161 | 12082.887 | — | — | — |
| L7-2 | en-US | -8706.104 | -6881.52 | 2630.67 | 3946.421 | 10569.652 | 526.778 | — | — |
| L7-2 | ja-JP | -8670.542 | -6852.442 | 2498.984 | 4009.436 | 10776.98 | 767.025 | — | — |
| L7-3 | en-US | 9621.375 | 10354.987 | 1176.728 | 8628.25 | 10383.753 | — | 508.904 | — |
| L7-3 | ja-JP | 6530.41 | 6952.52 | 783.041 | 5835.386 | 6970.183 | — | 412.372 | — |
| L7-4 | en-US | 802.864 | 1574.917 | 1305.376 | 1379.334 | 4216.175 | — | — | — |
| L7-4 | ja-JP | 906.344 | 1748.346 | 1351.058 | 1414.892 | 4110.77 | — | — | — |
| L7-5 | en-US | 915.071 | 1619.496 | 1014.358 | 1242.404 | 6137.587 | — | — | 61.417 |
| L7-5 | ja-JP | 1197.648 | 1884.049 | 933.64 | 1146.804 | 6040.093 | — | — | 56.245 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
