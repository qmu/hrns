# hrns desktop text v4 · background + drive · live · vm · 2026-12-25T07:54:34.510151+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_background) | — | False |
| L7-1 (background) | ja-JP | — | 10093.652 | 10893.197 | 11145.311 | — | 18706.371 | 1 | 0 | 0 | fail (unsupported_background) | — | False |
| L7-2 (background) | en-US | — | 5556.074 | 6543.989 | 6887.347 | 21702.079 | 21715.728 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 3167.398 | 6027.449 | 7281.856 | 18165.693 | 18269.856 | 9 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9236.229 | 9880.147 | 10342.359 | 14353.827 | 14391.554 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6554.111 | 7241.759 | 8459.877 | 22012.955 | 22096.203 | 5 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 2686.631 | 5715.787 | 5970.12 | — | 31194.823 | 8 | 0 | 8 | fail (state or operation mismatch) | True | False |
| L7-4 (drive) | ja-JP | — | 4897.132 | 10577.648 | 10950.721 | — | 71152.116 | 10 | 0 | 11 | fail (confirmation_required) | True | False |
| L7-5 (drive) | en-US | — | 7439.011 | 9290.968 | 9683.262 | — | 82537.618 | 9 | 0 | 8 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 8176.436 | 8835.399 | 9171.585 | — | 76918.445 | 7 | 0 | 7 | fail (overlay_draw_timeout) | False | False |

State success 6/8 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | 11145.311 | 11599.529 | 1409.779 | 4042.955 | 18706.371 | — | — | — |
| L7-2 | en-US | -3145.329 | — | 3407.342 | 4068.755 | 21715.728 | 11683.052 | — | — |
| L7-2 | ja-JP | -2726.299 | — | 3175.401 | 4606.465 | 18269.856 | 8261.701 | — | — |
| L7-3 | en-US | 10342.359 | 10954.289 | 3317.535 | 10511.105 | 14391.554 | — | 1226.869 | — |
| L7-3 | ja-JP | 8459.877 | — | 5314.167 | 7408.132 | 22096.203 | — | 2353.887 | — |
| L7-4 | en-US | 5970.12 | 6953.587 | 11007.818 | 13162.466 | 31194.823 | — | — | — |
| L7-4 | ja-JP | 10950.721 | — | 10809.146 | 34379.462 | 71152.116 | — | — | — |
| L7-5 | en-US | 9683.262 | 10485.67 | 10575.488 | 18732.905 | 82537.618 | — | — | 233.189 |
| L7-5 | ja-JP | 9171.585 | 11422.023 | 10076.393 | 21923.098 | 76918.445 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- late_on

- overlay_draw_timeout

- state or operation mismatch

- unsupported_background
