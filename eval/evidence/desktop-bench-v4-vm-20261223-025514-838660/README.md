# hrns desktop text v4 · background + drive · live · vm · 2026-12-22T17:55:43.238945+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 999310d927f1d8c4b687d42f88ca72c79fb6e6a2
Binary SHA-256 `d16fadcc8235f21a8dc104dc4ba77cde8aefec8646cc9037c522a7c89ef1bbf7`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 15075.505 | 15510.589 | 15679.609 | — | 31372.553 | 10 | 0 | 3 | fail (completion_unconfirmed) | True | True |
| L7-1 (background) | ja-JP | — | 15438.659 | 15855.9 | 16014.033 | — | 32611.94 | 10 | 0 | 3 | fail (completion_unconfirmed) | True | True |
| L7-2 (background) | en-US | — | 2276.794 | 2535.547 | 2678.55 | 25162.336 | 25175.75 | 10 | 1 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1729.918 | 1986.553 | 2133.103 | 28417.606 | 28430.383 | 10 | 1 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 2357.743 | 2761.708 | 9243.28 | — | 9693.31 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 1535.546 | 1938.802 | 6345.89 | — | 6804.935 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 5884.151 | 6355.758 | 6547.481 | — | 30341.346 | 7 | 0 | 9 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 5554.593 | 6015.738 | 6207.711 | — | 27211.135 | 6 | 0 | 7 | fail (state or operation mismatch) | False | False |
| L7-5 (drive) | en-US | — | 5112.828 | 5381.293 | 5520.56 | — | 48436.414 | 11 | 0 | 14 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | 5742.412 | 6069.223 | 6624.476 | — | 35276.335 | 9 | 0 | 10 | fail (unsupported_drive) | — | False |

State success 7/8 measured. Verifier rejected 2/7 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 15679.609 | 15956.117 | 1608.42 | 4854.409 | 31372.553 | — | — | — |
| L7-1 | ja-JP | 16014.033 | 16292.998 | 1598.783 | 4821.514 | 32611.94 | — | — | — |
| L7-2 | en-US | -7355.952 | -1395.219 | 5428.448 | 8382.807 | 25175.75 | 15141.248 | — | — |
| L7-2 | ja-JP | -7917.922 | -1811.531 | 6565.044 | 7986.536 | 28430.383 | 18379.358 | — | — |
| L7-3 | en-US | 9243.28 | 9672.163 | 9379.034 | 9379.034 | 9693.31 | — | 140.651 | — |
| L7-3 | ja-JP | 6345.89 | 6788.189 | 6461.355 | 6461.355 | 6804.935 | — | 232.098 | — |
| L7-4 | en-US | 6547.481 | 10311.82 | 10051.257 | 12332.114 | 30341.346 | — | — | — |
| L7-4 | ja-JP | 6207.711 | 6943.232 | 8442.997 | 11772.804 | 27211.135 | — | — | — |
| L7-5 | en-US | 5520.56 | 7936.21 | 7571.514 | 9871.953 | 48436.414 | — | — | 195.913 |
| L7-5 | ja-JP | 6624.476 | 9112.628 | 4244.223 | 8781.185 | 35276.335 | — | — | 222.412 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- state or operation mismatch

- unsupported_drive
