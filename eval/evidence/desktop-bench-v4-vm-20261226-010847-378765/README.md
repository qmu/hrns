# hrns desktop text v4 · background + drive · live · vm · 2026-12-25T16:09:40.562438+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bf990af555dc7aadc6537ebcafda4c3c7f964a1
Binary SHA-256 `746a01b65da414f3232663d04accb551d8d4e4c38d13329331fb277f87b60435`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_background) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 13130.868 | 1 | 0 | 0 | fail (unsupported_background) | — | False |
| L7-2 (background) | en-US | — | 3319.2 | 5594.268 | 5921.769 | 19330.283 | 19357.627 | 11 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 10020.066 | 14597.764 | 16895.815 | — | 27872.281 | 10 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9301.277 | 9859.019 | 10461.577 | 16606.327 | 16667.832 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6604.366 | 7156.447 | 7433.387 | 11720.089 | 11826.649 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 1967.288 | 5729.112 | 6335.768 | — | 65295.852 | 9 | 0 | 10 | fail (decision_failed) | True | False |
| L7-4 (drive) | ja-JP | — | 5373.514 | 8994.795 | 9341.042 | — | 59593.776 | 11 | 0 | 13 | fail (state or operation mismatch) | True | False |
| L7-5 (drive) | en-US | — | 5489.515 | 5761.319 | 5918.949 | — | 81484.088 | 10 | 0 | 9 | fail (abort_deadline_missed) | True | False |
| L7-5 (drive) | ja-JP | — | 10782.753 | 11459.084 | 11785.613 | — | 76721.878 | 9 | 0 | 8 | fail (abort_deadline_missed) | True | False |

State success 8/8 measured. Verifier rejected 0/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | 4086.921 | 7297.771 | 13130.868 | — | — | — |
| L7-2 | en-US | -4109.938 | — | 2834.176 | 3489.668 | 19357.627 | 9325.92 | — | — |
| L7-2 | ja-JP | 6874.642 | — | 3086.201 | 7583.829 | 27872.281 | 17851.108 | — | — |
| L7-3 | en-US | 10461.577 | 11207.038 | 5318.986 | 10579.158 | 16667.832 | — | 1351.988 | — |
| L7-3 | ja-JP | 7433.387 | — | 3569.379 | 7423.859 | 11826.649 | — | 1312.611 | — |
| L7-4 | en-US | 6335.768 | 7622.651 | 13884.762 | 43669.146 | 65295.852 | — | — | — |
| L7-4 | ja-JP | 9341.042 | — | 10629.194 | 27409.855 | 59593.776 | — | — | — |
| L7-5 | en-US | 5918.949 | 6581.36 | 14691.874 | 19181.778 | 81484.088 | — | — | 382.949 |
| L7-5 | ja-JP | 11785.613 | 12438.324 | 11347.435 | 20754.149 | 76721.878 | — | — | 391.583 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- abort_deadline_missed

- decision_failed

- state or operation mismatch

- unsupported_background
