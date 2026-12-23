# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T21:03:07.323621+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 6143.124 | 6581.118 | 6761.57 | — | 10709.548 | 1 | 0 | 0 | fail (target_denied) | False | False |
| L7-1 (background) | ja-JP | — | 3502.368 | 3919.809 | 4091.735 | — | 5312.94 | 1 | 0 | 0 | fail (target_denied) | False | False |
| L7-2 (background) | en-US | — | 1772.446 | 2434.546 | 2672.272 | 15210.266 | 15228.064 | 11 | 0 | 0 | fail (state or operation mismatch) | False | False |
| L7-2 (background) | ja-JP | — | 2909.799 | 4762.302 | 4976.641 | 16314.152 | 16329.324 | 10 | 0 | 0 | fail (state or operation mismatch) | False | False |
| L7-3 (background) | en-US | — | 10386.779 | 10790.973 | 11093.379 | 14580.104 | 14590.783 | 4 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 8309.488 | 8712.91 | 8948.153 | 12836.947 | 12854.823 | 6 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 5708.176 | 6190.662 | 6394.216 | — | 51309.906 | 8 | 0 | 7 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 5795.804 | 6299.865 | 6507.491 | — | 53678.431 | 7 | 0 | 6 | fail (confirmation_required) | False | False |
| L7-5 (drive) | en-US | — | 12837.148 | 13101.645 | 13254.472 | — | 67808.683 | 9 | 0 | 8 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 6493.183 | 6767.813 | 6922.576 | — | 51628.728 | 8 | 0 | 7 | pass | True | False |

State success 2/10 measured. Verifier rejected 0/2 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 6761.57 | 7037.979 | 754.758 | 4683.087 | 10709.548 | — | — | — |
| L7-1 | ja-JP | 4091.735 | 4375.36 | 773.07 | 2010.258 | 5312.94 | — | — | — |
| L7-2 | en-US | -7333.803 | — | 2382.128 | 2972.225 | 15228.064 | 5221.989 | — | — |
| L7-2 | ja-JP | -5055.651 | — | 2308.554 | 3808.898 | 16329.324 | 6297.032 | — | — |
| L7-3 | en-US | 11093.379 | 11561.119 | 3005.601 | 9058.503 | 14590.783 | — | 1974.876 | — |
| L7-3 | ja-JP | 8948.153 | — | 2324.442 | 3402.603 | 12854.823 | — | 2823.681 | — |
| L7-4 | en-US | 6394.216 | 7179.674 | 11369.338 | 17261.209 | 51309.906 | — | — | — |
| L7-4 | ja-JP | 6507.491 | 7467.456 | 7905.721 | 20568.739 | 53678.431 | — | — | — |
| L7-5 | en-US | 13254.472 | 13962.305 | 7496.231 | 18119.933 | 67808.683 | — | — | 177.621 |
| L7-5 | ja-JP | 6922.576 | 7535.476 | 7042.613 | 17305.019 | 51628.728 | — | — | 182.936 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- late_on

- state or operation mismatch

- target_denied
