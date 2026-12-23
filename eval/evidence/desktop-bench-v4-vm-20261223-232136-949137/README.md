# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T14:22:06.230003+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | 55704.094 | 7 | 0 | 2 | fail (target_denied) | False | False |
| L7-1 (background) | ja-JP | — | 55981.488 | 56399.022 | 56564.192 | — | 86552.079 | 12 | 1 | 4 | fail (step_limit) | False | False |
| L7-2 (background) | en-US | — | 1733.627 | 3154.569 | 3301.364 | 43721.584 | 43733.607 | 9 | 4 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1668.149 | 3214.459 | 3374.233 | 50315.734 | 50332.624 | 10 | 3 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 3239.632 | 3646.474 | 9241.092 | — | 9753.726 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 5386.821 | 5794.458 | 6373.389 | — | 6830.67 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2285.036 | 2761.898 | 2991.474 | — | 33432.389 | 5 | 0 | 4 | fail (target_changed) | False | False |
| L7-4 (drive) | ja-JP | — | 23409.042 | 23910.325 | 24154.123 | — | 85091.886 | 7 | 0 | 6 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 4281.738 | 4561.22 | 4708.368 | — | 42024.184 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 8876.299 | 9150.625 | 9293.496 | — | 44782.624 | 8 | 0 | 7 | pass | True | False |

State success 6/10 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 4842.686 | 32632.53 | 55704.094 | — | — | — |
| L7-1 | ja-JP | 56564.192 | 56850.779 | 3821.714 | 8850.951 | 86552.079 | — | — | — |
| L7-2 | en-US | -6756.522 | 12919.851 | 7275.474 | 22720.123 | 43733.607 | 33675.721 | — | — |
| L7-2 | ja-JP | -6629.227 | — | 7891.049 | 22987.811 | 50332.624 | 40329.164 | — | — |
| L7-3 | en-US | 9241.092 | 9735.263 | 9413.684 | 9413.684 | 9753.726 | — | 117.428 | — |
| L7-3 | ja-JP | 6373.389 | 6815.414 | 6510.392 | 6510.392 | 6830.67 | — | 252.497 | — |
| L7-4 | en-US | 2991.474 | 3932.144 | 7143.931 | 22299.814 | 33432.389 | — | — | — |
| L7-4 | ja-JP | 24154.123 | 25138.326 | 24779.515 | 35956.778 | 85091.886 | — | — | — |
| L7-5 | en-US | 4708.368 | 5222.521 | 5950.333 | 10426.196 | 42024.184 | — | — | 184.932 |
| L7-5 | ja-JP | 9293.496 | 9825.163 | 6245.871 | 12768.669 | 44782.624 | — | — | 160.888 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed

- state or operation mismatch

- step_limit

- target_changed

- target_denied
