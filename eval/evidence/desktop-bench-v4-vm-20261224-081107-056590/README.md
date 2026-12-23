# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T23:11:36.994263+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | 8576.729 | 2 | 0 | 0 | fail (decision_failed) | False | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 7734.383 | 2 | 0 | 0 | fail (decision_failed) | False | False |
| L7-2 (background) | en-US | — | 2586.417 | 5405.249 | 5643.341 | 15417.366 | 15431.541 | 11 | 0 | 4 | fail (state or operation mismatch) | False | False |
| L7-2 (background) | ja-JP | — | 1445.915 | 1857.354 | 2077.825 | 13415.72 | 13445.12 | 11 | 0 | 3 | fail (state or operation mismatch) | False | False |
| L7-3 (background) | en-US | — | 9248.681 | 9656.273 | 9954.711 | 16560.263 | 16581.222 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6278.986 | 6682.884 | 6930.399 | 10388.204 | 10405.777 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 4661.824 | 5144.123 | 5363.546 | — | 88575.805 | 11 | 0 | 10 | fail (confirmation_required) | False | False |
| L7-4 (drive) | ja-JP | — | 12622.21 | 13137.424 | 13355.641 | — | 81506.514 | 8 | 0 | 9 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 7265.958 | 7539.029 | 7695.966 | — | 36568.589 | 7 | 0 | 6 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | 4463.721 | 4742.357 | 4889.201 | — | 53289.479 | 7 | 0 | 6 | pass | True | False |

State success 3/9 measured. Verifier rejected 0/3 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 777.279 | 7105.142 | 8576.729 | — | — | — |
| L7-1 | ja-JP | — | — | 636.89 | 6570.747 | 7734.383 | — | — | — |
| L7-2 | en-US | -4389.554 | — | 2523.274 | 3108.842 | 15431.541 | 5398.646 | — | — |
| L7-2 | ja-JP | -7964.054 | — | 1956.127 | 2402.03 | 13445.12 | 3403.241 | — | — |
| L7-3 | en-US | 9954.711 | 10396.512 | 6146.052 | 10060.593 | 16581.222 | — | 841.596 | — |
| L7-3 | ja-JP | 6930.399 | — | 2942.583 | 7119.723 | 10405.777 | — | 802.622 | — |
| L7-4 | en-US | 5363.546 | 6178.38 | 7938.81 | 20082.337 | 88575.805 | — | — | — |
| L7-4 | ja-JP | 13355.641 | 14143.369 | 13866.226 | 57487.572 | 81506.514 | — | — | — |
| L7-5 | en-US | 7695.966 | 8305.233 | 5000.857 | 8411.794 | 36568.589 | — | — | 167.554 |
| L7-5 | ja-JP | 4889.201 | 5600.103 | 7608.364 | 12187.515 | 53289.479 | — | — | 162.411 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- state or operation mismatch

- unsupported_drive
