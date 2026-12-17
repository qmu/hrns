# hrns desktop voice · live · 2026-12-17T18:20:51.402120+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 7ede58182a9c381b9e75e8451a3a391b99eef0d6 (working tree build)
Binary SHA-256 `615083f3dded1e0125a6613218b67e47dc84a16123683a21f90574d5776a1c23`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 233.767 | 5478.64 | — | — | — | 5744.155 | 2 | 1 | 0 | fail |
| search | ja-JP | 339.026 | 4408.686 | — | — | — | 4639.761 | 2 | 1 | 0 | fail |
| answer | en-US | 209.579 | — | — | — | 4539.221 | 4550.791 | 0 | 1 | 0 | pass |
| answer | ja-JP | 238.101 | — | — | — | 3693.856 | 3705.834 | 0 | 1 | 0 | pass |
| scroll | en-US | 179.975 | 786.204 | 1584.96 | 1730.941 | — | 2229.483 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 215.693 | 930.182 | 1199.088 | 1340.244 | — | 1969.94 | 0 | 0 | 0 | pass |
| find | en-US | 181.583 | 803.516 | 1076.29 | 1221.636 | — | 1916.005 | 0 | 0 | 0 | pass |
| find | ja-JP | 229.585 | 856.429 | 1127.407 | 1267.856 | — | 1932.495 | 0 | 0 | 0 | pass |
| click | en-US | 216.529 | 1104.541 | 1642.068 | 1862.396 | — | 3176.142 | 2 | 0 | 2 | pass |
| click | ja-JP | 207.29 | 1140.593 | 1667.936 | 1889.145 | — | 3026.637 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 195.173 | 757.256 | 1270.132 | 1488.29 | — | 2162.909 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 277.364 | 876.613 | 1391.767 | 1614.211 | — | 2280.501 | 0 | 0 | 0 | pass |

- confirmation_required

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 4539.221 / 3693.856 | 2120 | Freefall stub · speech end to answer |
| scroll | 1730.941 / 1340.244 | 878 | Freefall stub · speech end to action |
| scroll | 1730.941 / 1340.244 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1221.636 / 1267.856 | 2088 | Freefall stub · speech end to action |
| click | 1862.396 / 1889.145 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1488.29 / 1614.211 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
