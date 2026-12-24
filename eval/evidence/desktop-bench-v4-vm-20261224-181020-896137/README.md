# hrns desktop text v4 · background + drive · live · vm · 2026-12-24T09:10:55.915122+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 5315.266 | 5745.984 | 5938.987 | 18022.898 | 18078.827 | 3 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 5830.353 | 6248.651 | 6429.045 | 19853.272 | 19916.151 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 1995.158 | 2417.678 | 2686.436 | 15838.923 | 15851.464 | 11 | 0 | 5 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1940.539 | 2366.948 | 2580.078 | 14793.353 | 14815.237 | 11 | 0 | 5 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9096.006 | 9500.369 | 9783.956 | 15992.438 | 16005.191 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6134.995 | 6537.903 | 6762.922 | 9667.917 | 9678.987 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 3834.975 | 4299.937 | 4526.981 | — | 72567.197 | 10 | 0 | 9 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 4036.762 | 4528.734 | 4842.302 | — | 75764.211 | 8 | 0 | 8 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 5607.824 | 5884.945 | 6063.3 | — | 45998.107 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 6629.131 | 6908.808 | 7078.741 | — | 62369.555 | 8 | 0 | 7 | fail (unsupported_drive) | — | False |

State success 7/9 measured. Verifier rejected 0/7 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 5938.987 | 6243.408 | 835.639 | 3855.435 | 18078.827 | — | — | — |
| L7-1 | ja-JP | 6429.045 | 6720.761 | 808.232 | 4587.453 | 19916.151 | — | — | — |
| L7-2 | en-US | -7348.237 | — | 2512.834 | 3056.24 | 15851.464 | 5816.791 | — | — |
| L7-2 | ja-JP | -7427.615 | — | 2299.26 | 2843.097 | 14815.237 | 4807.544 | — | — |
| L7-3 | en-US | 9783.956 | 10364.749 | 5611.966 | 10000.457 | 16005.191 | — | 671.805 | — |
| L7-3 | ja-JP | 6762.922 | — | 2328.743 | 7068.173 | 9678.987 | — | 659.807 | — |
| L7-4 | en-US | 4526.981 | 5485.77 | 8685.91 | 16506.63 | 72567.197 | — | — | — |
| L7-4 | ja-JP | 4842.302 | 5836.38 | 17003.175 | 34034.918 | 75764.211 | — | — | — |
| L7-5 | en-US | 6063.3 | 6730.159 | 5400.673 | 12503.356 | 45998.107 | — | — | 167.791 |
| L7-5 | ja-JP | 7078.741 | 7820.301 | 7356.421 | 22346.345 | 62369.555 | — | — | 224.275 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed

- state or operation mismatch

- unsupported_drive
