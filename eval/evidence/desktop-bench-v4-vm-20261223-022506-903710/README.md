# hrns desktop text v4 · background + drive · live · vm · 2026-12-22T17:25:37.036871+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 2271ed7c6b91218ec76ae4cbc38094ac75c5ba44
Binary SHA-256 `30f4c622d7916738afe4239f41b5971b626b13d46dfc7bf2d723525c27e5cb5d`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 16263.339 | 16757.562 | 17047.759 | — | 41477.055 | 11 | 0 | 3 | fail (decision_failed) | True | False |
| L7-1 (background) | ja-JP | — | 20266.089 | 20690.924 | 20908.025 | — | 41972.971 | 10 | 0 | 3 | fail (decision_failed) | True | False |
| L7-2 (background) | en-US | — | 2048.079 | 2310.516 | 2454.108 | 25265.052 | 25338.607 | 10 | 1 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 2577.577 | 2861.438 | 3006.49 | — | 28166.642 | 10 | 0 | 3 | fail (decision_failed) | False | False |
| L7-3 (background) | en-US | — | 2569.342 | 2972.846 | 9363.958 | — | 9911.851 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 1759.57 | 2171.037 | 6368.993 | — | 6844.724 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 6095.166 | 6566.587 | 6776.875 | — | 30823.563 | 7 | 0 | 9 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 5678.844 | 6139.229 | 6338.846 | — | 16068.315 | 3 | 0 | 2 | fail (decision_unavailable) | False | False |
| L7-5 (drive) | en-US | — | — | — | — | — | 5635.999 | 1 | 0 | 1 | fail (decision_unavailable) | False | False |
| L7-5 (drive) | ja-JP | — | 5078.019 | 5349.991 | 5497.059 | — | 24413.557 | 7 | 0 | 6 | pass | True | False |

State success 7/10 measured. Verifier rejected 0/7 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 17047.759 | 17396.009 | 2058.709 | 4778.469 | 41477.055 | — | — | — |
| L7-1 | ja-JP | 20908.025 | 21232.052 | 2298.414 | 5600.925 | 41972.971 | — | — | — |
| L7-2 | en-US | -7585.789 | -1573.396 | 5055.246 | 8104.225 | 25338.607 | 15298.71 | — | — |
| L7-2 | ja-JP | -7028.772 | -2741.762 | 6529.596 | 8617.454 | 28166.642 | 18131.38 | — | — |
| L7-3 | en-US | 9363.958 | 9858.214 | 9246.678 | 9246.678 | 9911.851 | — | 246.563 | — |
| L7-3 | ja-JP | 6368.993 | 6813.218 | 6334.701 | 6334.701 | 6844.724 | — | 264.451 | — |
| L7-4 | en-US | 6776.875 | 9867.498 | 9431.15 | 12679.032 | 30823.563 | — | — | — |
| L7-4 | ja-JP | 6338.846 | 7099.643 | 6730.259 | 8894.101 | 16068.315 | — | — | — |
| L7-5 | en-US | — | — | 5273.284 | 5273.284 | 5635.999 | — | — | — |
| L7-5 | ja-JP | 5497.059 | 6178.248 | 3180.144 | 6146.093 | 24413.557 | — | — | 252.167 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed

- decision_unavailable

- state or operation mismatch
