# hrns desktop voice · live · 2026-12-17T01:42:01.429318+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · dce98156ed885f0b9e254e5b29962b7108d097b2 (working tree build)
Binary SHA-256 `91034827825d1368b15198f5fc668fd862e99b1c9ff56f5594906bdd8b7984ae`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 321.305 | — | — | — | — | — | — | — | — | fail |
| search | ja-JP | 371.277 | — | — | — | — | — | — | — | — | fail |
| answer | en-US | 203.076 | — | — | — | 18229.93 | 18241.635 | 0 | 1 | 1 | fail |
| answer | ja-JP | 246.649 | — | — | — | 6081.326 | 6093.044 | 0 | 1 | 1 | pass |
| scroll | en-US | 192.332 | 862.449 | 1433.636 | 1570.158 | — | 2091.619 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 425.148 | 1092.749 | 1362.628 | 1498.724 | — | 2182.561 | 0 | 0 | 0 | pass |
| find | en-US | 203.766 | 1767.439 | 2064.146 | 2300.15 | — | 3080.194 | 0 | 0 | 0 | pass |
| find | ja-JP | 269.194 | 914.553 | 1191.196 | 1333.843 | — | 1974.086 | 0 | 0 | 0 | pass |
| click | en-US | 234.373 | 1172.907 | 1699.485 | 1919.695 | — | 3302.67 | 2 | 0 | 3 | pass |
| click | ja-JP | 228.973 | 1282.6 | 1822.988 | 2040.773 | — | 3292.135 | 2 | 0 | 3 | pass |
| exact-label click | en-US | 183.592 | 786.987 | 1301.872 | 1518.233 | — | 2137.751 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 371.506 | 1911.784 | 2435.227 | 2666.735 | — | 3286.513 | 0 | 0 | 0 | pass |

- TimeoutError during voice or fixture wait

- fixture or operation mismatch

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 18229.93 / 6081.326 | 2120 | Freefall stub · speech end to answer |
| scroll | 1570.158 / 1498.724 | 878 | Freefall stub · speech end to action |
| scroll | 1570.158 / 1498.724 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 2300.15 / 1333.843 | 2088 | Freefall stub · speech end to action |
| click | 1919.695 / 2040.773 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1518.233 / 2666.735 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
