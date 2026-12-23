# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T22:04:58.085097+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | 6994.502 | 2 | 0 | 0 | fail (decision_failed) | False | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 5374.362 | 2 | 0 | 0 | fail (decision_failed) | False | False |
| L7-2 (background) | en-US | — | 2918.339 | 4886.305 | 5124.729 | 16328.444 | 16340.609 | 11 | 0 | 4 | fail (state or operation mismatch) | False | False |
| L7-2 (background) | ja-JP | — | 2675.95 | 3142.415 | 5392.828 | 16419.695 | 16434.002 | 11 | 0 | 4 | fail (state or operation mismatch) | False | False |
| L7-3 (background) | en-US | — | 9324.287 | 9727.468 | 10025.778 | 15122.038 | 15136.029 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6110.127 | 6514.438 | 6742.893 | 10341.606 | 10358.36 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1035 total_ms=15169 A_reask ttfb_ms=1409 total_ms=1705, step 2 continue A ttfb_ms=1311 total_ms=6505 C1 ttfb_ms=2820 total_ms=2823, step 3 continue A ttfb_ms=1149 total_ms=5056, step 4 continue A ttfb_ms=1207 total_ms=19030 A_reask ttfb_ms=1359 total_ms=1561, step 5 continue A ttfb_ms=1187 total_ms=6706, step 6 continue A ttfb_ms=1288 total_ms=14464, step 7 in_progress pending A) | — | False |
| L7-4 (drive) | ja-JP | — | 5238.965 | 5735.492 | 5976.665 | — | 17830.763 | 4 | 0 | 3 | fail (target_changed) | False | False |
| L7-5 (drive) | en-US | — | 7348.017 | 7618.941 | 7770.784 | — | 41818.253 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 6177.054 | 6463.187 | 6604.954 | — | 57301.358 | 8 | 0 | 7 | pass | True | False |

State success 4/9 measured. Verifier rejected 0/4 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 860.332 | 5542.589 | 6994.502 | — | — | — |
| L7-1 | ja-JP | — | — | 638.827 | 4231.674 | 5374.362 | — | — | — |
| L7-2 | en-US | -4899.41 | — | 2388.572 | 2746.119 | 16340.609 | 6316.47 | — | — |
| L7-2 | ja-JP | -4650.686 | — | 2299.328 | 3539.315 | 16434.002 | 6390.488 | — | — |
| L7-3 | en-US | 10025.778 | 10485.609 | 4620.957 | 10208.131 | 15136.029 | — | 911.141 | — |
| L7-3 | ja-JP | 6742.893 | — | 2990.234 | 7051.764 | 10358.36 | — | 631.964 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | 5976.665 | 6721.104 | 6431.171 | 8389.064 | 17830.763 | — | — | — |
| L7-5 | en-US | 7770.784 | 8295.398 | 6581.195 | 8546.875 | 41818.253 | — | — | 162.844 |
| L7-5 | ja-JP | 6604.954 | 7141.59 | 6848.222 | 18212.425 | 57301.358 | — | — | 170.565 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1035 total_ms=15169 A_reask ttfb_ms=1409 total_ms=1705, step 2 continue A ttfb_ms=1311 total_ms=6505 C1 ttfb_ms=2820 total_ms=2823, step 3 continue A ttfb_ms=1149 total_ms=5056, step 4 continue A ttfb_ms=1207 total_ms=19030 A_reask ttfb_ms=1359 total_ms=1561, step 5 continue A ttfb_ms=1187 total_ms=6706, step 6 continue A ttfb_ms=1288 total_ms=14464, step 7 in_progress pending A

- decision_failed

- state or operation mismatch

- target_changed
