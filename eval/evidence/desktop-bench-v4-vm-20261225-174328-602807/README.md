# hrns desktop text v4 · background + drive · live · vm · 2026-12-25T08:44:08.177142+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a505d9a09312e71992700290d88176f60fa03670
Binary SHA-256 `7fb23821360aeba152ce678c48b321a0cdb50a469ea7f6408470cb5153fbf9e2`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 9430.884 | 9890.294 | 10416.668 | — | 36480.237 | 5 | 0 | 0 | fail (unsupported_background) | — | False |
| L7-1 (background) | ja-JP | — | 8890.068 | 9307.808 | 10390.349 | — | 69019.106 | 9 | 0 | 0 | fail (unsupported_background) | — | False |
| L7-2 (background) | en-US | — | 5096.768 | 5585.608 | 6242.373 | 19874.821 | 19911.511 | 10 | 0 | 2 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 6940.213 | 9780.932 | 12810.187 | 22914.472 | 22949.224 | 11 | 0 | 5 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9437.315 | 10312.297 | 11330.964 | 15216.389 | 15256.27 | 3 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 6263.89 | — | 9750.289 | — | 14463.848 | 3 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 5238.737 | 9521.916 | 10057.205 | — | 55179.54 | 11 | 0 | 11 | fail (invalid_canvas_input) | False | False |
| L7-4 (drive) | ja-JP | — | 3070.074 | 6923.118 | 7340.651 | — | 61961.913 | 10 | 0 | 10 | pass | True | False |
| L7-5 (drive) | en-US | — | 8098.234 | 8380.71 | 8533.624 | — | 73330.753 | 8 | 0 | 7 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 5466.281 | 6090.805 | 6357.913 | — | 75153.91 | 9 | 0 | 8 | fail (abort_deadline_missed) | True | False |

State success 5/8 measured. Verifier rejected 0/5 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 10416.668 | 11086.575 | 2014.901 | 5176.833 | 36480.237 | — | — | — |
| L7-1 | ja-JP | 10390.349 | 11059.99 | 1745.664 | 11866.816 | 69019.106 | — | — | — |
| L7-2 | en-US | -3783.054 | — | 2819.3 | 5711.328 | 19911.511 | 9886.084 | — | — |
| L7-2 | ja-JP | 2803.069 | — | 3173.712 | 3416.697 | 22949.224 | 12942.106 | — | — |
| L7-3 | en-US | 11330.964 | 12265.728 | 2904.901 | 11550.182 | 15256.27 | — | 2210.33 | — |
| L7-3 | ja-JP | 9750.289 | — | 3896.672 | 7383.664 | 14463.848 | — | 3646.959 | — |
| L7-4 | en-US | 10057.205 | 11167.879 | 9862.122 | 22062.273 | 55179.54 | — | — | — |
| L7-4 | ja-JP | 7340.651 | 8291.91 | 9896.591 | 25461.502 | 61961.913 | — | — | — |
| L7-5 | en-US | 8533.624 | 9302.839 | 10888.762 | 19215.282 | 73330.753 | — | — | 248.388 |
| L7-5 | ja-JP | 6357.913 | 7222.18 | 10143.126 | 20853.885 | 75153.91 | — | — | 692.92 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- abort_deadline_missed

- invalid_canvas_input

- late_on

- state or operation mismatch

- unsupported_background
