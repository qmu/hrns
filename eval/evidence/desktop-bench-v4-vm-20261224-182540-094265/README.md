# hrns desktop text v4 · background + drive · live · vm · 2026-12-24T09:26:23.633795+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e611a9180b0df9516f849d7ff7845afad4f79d36
Binary SHA-256 `250b37b75651ee72290653c2c6ee082f976f0bf611f1b93a88fe906a87eb8f97`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 7322.077 | 8200.955 | 8487.685 | — | 17880.828 | 2 | 0 | 0 | fail (action_failed) | False | False |
| L7-1 (background) | ja-JP | — | 6203.476 | 6620.263 | 6810.837 | 21880.13 | 21943.186 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 1914.188 | 2349.289 | 2561.606 | 13878.472 | 13906.806 | 10 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 2538.459 | 3083.778 | 5199.482 | 15956.948 | 15980.27 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9231.221 | 9636.817 | 9917.959 | 13139.101 | 13151.835 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6372.221 | 6866.469 | 7095.198 | 10796.555 | 10864.147 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) | — | False |
| L7-4 (drive) | ja-JP | — | 6281.985 | 6764.925 | 6999.938 | — | 50203.206 | 10 | 0 | 9 | fail (effect_not_observed) | False | False |
| L7-5 (drive) | en-US | — | 12936.122 | 13256.835 | 13403.73 | — | 65361.438 | 8 | 0 | 7 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | 9191.761 | 9468.839 | 9614.391 | — | 48099.285 | 8 | 0 | 7 | pass | True | False |

State success 6/8 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 8487.685 | 9061.285 | 1154.515 | 2160.206 | 17880.828 | — | — | — |
| L7-1 | ja-JP | 6810.837 | 7134.959 | 1028.626 | 4226.662 | 21943.186 | — | — | — |
| L7-2 | en-US | -7460.461 | — | 2774.815 | 3434.049 | 13906.806 | 3884.739 | — | — |
| L7-2 | ja-JP | -4805.893 | — | 2429.307 | 2844.567 | 15980.27 | 5974.895 | — | — |
| L7-3 | en-US | 9917.959 | 10371.969 | 2728.357 | 9968.497 | 13151.835 | — | 797.777 | — |
| L7-3 | ja-JP | 7095.198 | — | 3238.371 | 7153.299 | 10864.147 | — | 974.933 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | 6999.938 | 7834.818 | 5880.053 | 8083.363 | 50203.206 | — | — | — |
| L7-5 | en-US | 13403.73 | 14149.432 | 8904.531 | 17965.341 | 65361.438 | — | — | 192.624 |
| L7-5 | ja-JP | 9614.391 | 10339.068 | 8136.408 | 10231.23 | 48099.285 | — | — | 163.437 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- action_failed

- effect_not_observed

- state or operation mismatch

- unsupported_drive
