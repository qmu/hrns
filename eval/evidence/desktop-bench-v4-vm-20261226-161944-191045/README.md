# hrns desktop text v4 · background + drive · live · vm · 2026-12-26T07:20:14.190160+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `9b366e7c051639b8198830dfe3c26039f6fa3cb573069d368decadc6c90e7687`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 5811.478 | 6242.275 | 6399.49 | 18135.442 | 18206.112 | 4 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 4172.454 | 4588.709 | 4755.644 | 20788.623 | 20835.674 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 1660.668 | 2331.524 | 2529.352 | 15479.367 | 15522.365 | 11 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 3048.505 | 4800.718 | 5051.501 | 15033.48 | 15058.977 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9120.647 | 9525.124 | 9825.768 | 13395.799 | 13428.184 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6267.996 | 6673.843 | 6904.581 | 10569.987 | 10600.508 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2452.186 | 5295.969 | 5533.26 | — | 55231.619 | 10 | 0 | 11 | fail (completion_unconfirmed) | True | True |
| L7-4 (drive) | ja-JP | — | 2901.524 | 6510.503 | 6715.007 | — | 59351.803 | 9 | 0 | 10 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 8647.729 | 8930.375 | 9081.06 | — | 64977.179 | 7 | 0 | 7 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 14551.944 | 14867.382 | 15035.292 | — | 89623.806 | 8 | 0 | 8 | pass | True | False |

State success 9/10 measured. Verifier rejected 1/9 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 6399.49 | 6682.844 | 842.555 | 3185.116 | 18206.112 | — | — | — |
| L7-1 | ja-JP | 4755.644 | 5034.68 | 791.714 | 3126.559 | 20835.674 | — | — | — |
| L7-2 | en-US | -7482.243 | — | 2150.67 | 2760.821 | 15522.365 | 5510.77 | — | — |
| L7-2 | ja-JP | -4962.215 | — | 1986.77 | 2947.067 | 15058.977 | 5045.261 | — | — |
| L7-3 | en-US | 9825.768 | 10449.985 | 2893.914 | 10037.163 | 13428.184 | — | 719.045 | — |
| L7-3 | ja-JP | 6904.581 | — | 3165.62 | 6902.869 | 10600.508 | — | 797.907 | — |
| L7-4 | en-US | 5533.26 | 6418.106 | 5864.592 | 32667.24 | 55231.619 | — | — | — |
| L7-4 | ja-JP | 6715.007 | 7482.874 | 11926.057 | 39851.757 | 59351.803 | — | — | — |
| L7-5 | en-US | 9081.06 | 9707.702 | 9274.061 | 16099.809 | 64977.179 | — | — | 26.929 |
| L7-5 | ja-JP | 15035.292 | 15641.8 | 15342.985 | 17996.221 | 89623.806 | — | — | 43.645 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- decision_failed

- state or operation mismatch
