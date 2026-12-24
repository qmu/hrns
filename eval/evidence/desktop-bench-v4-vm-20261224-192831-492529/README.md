# hrns desktop text v4 · background + drive · live · vm · 2026-12-24T10:29:01.400337+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 7813.066 | 8243.015 | 8438.856 | 24141.948 | 24202.231 | 5 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 4100.303 | 4517.294 | 4692.294 | 21181.373 | 21226.429 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 2385.472 | 3012.759 | 5600.778 | 16170.783 | 16189.99 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 2321.858 | 2742.732 | 2963.15 | 14800.492 | 14818.891 | 10 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9271.321 | 9676.38 | 9956.057 | 13927.458 | 13941.651 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6164.258 | 6569.889 | 6801.73 | 10821.669 | 10839.874 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2164.891 | 5172.963 | 5378.601 | — | 28147.152 | 8 | 0 | 8 | fail (state or operation mismatch) | True | False |
| L7-4 (drive) | ja-JP | — | 2315.284 | 5249.732 | 5475.28 | — | 42445.825 | 9 | 0 | 9 | pass | True | False |
| L7-5 (drive) | en-US | — | 14026.763 | 14294.446 | 14459.634 | — | 64516.155 | 7 | 0 | 6 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | 13383.033 | 13658.574 | 13802.661 | — | 77907.919 | 8 | 0 | 7 | fail (unsupported_drive) | — | False |

State success 8/8 measured. Verifier rejected 0/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 8438.856 | 8743.913 | 914.81 | 4974.023 | 24202.231 | — | — | — |
| L7-1 | ja-JP | 4692.294 | 4977.173 | 915.604 | 2875.786 | 21226.429 | — | — | — |
| L7-2 | en-US | -4407.578 | — | 2356.479 | 2925.377 | 16189.99 | 6181.634 | — | — |
| L7-2 | ja-JP | -7055.899 | — | 2292.213 | 3226.733 | 14818.891 | 4799.842 | — | — |
| L7-3 | en-US | 9956.057 | 10414.544 | 3495.528 | 10117.135 | 13941.651 | — | 832.622 | — |
| L7-3 | ja-JP | 6801.73 | — | 3375.363 | 7138.441 | 10839.874 | — | 686.981 | — |
| L7-4 | en-US | 5378.601 | 6250.857 | 9845.702 | 11974.181 | 28147.152 | — | — | — |
| L7-4 | ja-JP | 5475.28 | 6411.62 | 6125.201 | 19443.899 | 42445.825 | — | — | — |
| L7-5 | en-US | 14459.634 | 15184.834 | 7961.222 | 17443.554 | 64516.155 | — | — | 164.273 |
| L7-5 | ja-JP | 13802.661 | 14569.299 | 14270.323 | 19998.605 | 77907.919 | — | — | 164.547 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- state or operation mismatch

- unsupported_drive
