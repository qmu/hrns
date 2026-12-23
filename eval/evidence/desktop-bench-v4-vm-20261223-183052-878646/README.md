# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T09:31:24.438314+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 36683.073 | 37119.795 | 37295.874 | — | 79059.267 | 11 | 1 | 2 | fail (state or operation mismatch) | True | False |
| L7-1 (background) | ja-JP | — | 51240.54 | 51659.902 | 51820.887 | — | 80341.752 | 10 | 0 | 4 | fail (unsupported_in_background) | False | False |
| L7-2 (background) | en-US | — | 2830.592 | 22104.394 | 22252.164 | — | 54213.055 | 11 | 4 | 5 | fail (completion_unconfirmed) | False | False |
| L7-2 (background) | ja-JP | — | 2252.725 | 30903.989 | 31045.837 | — | 49860.125 | 10 | 4 | 4 | fail (completion_unconfirmed) | False | False |
| L7-3 (background) | en-US | — | 10227.633 | 10634.206 | 10927.383 | — | 11383.751 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 8856.661 | 9260.069 | 9563.11 | — | 10046.208 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 4674.649 | 5180.538 | 5423.264 | — | 76744.908 | 6 | 0 | 5 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 4856.124 | 5368.248 | 5632.633 | — | 56438.19 | 6 | 0 | 5 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 6508.819 | 6784.577 | 6931.531 | — | 74744.105 | 6 | 0 | 6 | fail (decision_failed) | False | False |
| L7-5 (drive) | ja-JP | — | 2723.815 | 3008.128 | 3153.305 | — | 57032.526 | 8 | 0 | 7 | pass | True | False |

State success 2/10 measured. Verifier rejected 0/2 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 37295.874 | 37594.975 | 3417.482 | 11654.476 | 79059.267 | — | — | — |
| L7-1 | ja-JP | 51820.887 | 52104.184 | 4152.411 | 28203.356 | 80341.752 | — | — | — |
| L7-2 | en-US | 12217.926 | 30455.894 | 4133.763 | 28165.705 | 54213.055 | 44178.817 | — | — |
| L7-2 | ja-JP | 21025.879 | 26011.215 | 6410.388 | 15966.428 | 49860.125 | 39840.167 | — | — |
| L7-3 | en-US | 10927.383 | 11367.04 | 2161.373 | 8927.002 | 11383.751 | — | 1815.241 | — |
| L7-3 | ja-JP | 9563.11 | 10009.868 | 3788.49 | 5906.93 | 10046.208 | — | 3458.357 | — |
| L7-4 | en-US | 5423.264 | 6408.274 | 34972.603 | 35282.649 | 76744.908 | — | — | — |
| L7-4 | ja-JP | 5632.633 | 6569.654 | 10383.76 | 39425.089 | 56438.19 | — | — | — |
| L7-5 | en-US | 6931.531 | 7457.493 | 10378.524 | 34195.567 | 74744.105 | — | — | — |
| L7-5 | ja-JP | 3153.305 | 3857.717 | 7879.422 | 16786.119 | 57032.526 | — | — | 168.018 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- decision_failed

- late_on

- state or operation mismatch

- unsupported_in_background
