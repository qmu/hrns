# hrns desktop voice · live · 2026-12-17T01:25:07.440393+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 53e5e9c4a19abad8f245ec472d425200e094aa77 (working tree build)
Binary SHA-256 `0208321df9fc58d20446537b06903a1219347761c8a6de07f1bfb7136b63f481`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 623.241 | — | — | — | — | 2226.768 | 1 | 0 | 1 | fail |
| search | ja-JP | 329.476 | — | — | — | — | 1312.716 | 1 | 0 | 1 | fail |
| answer | en-US | 229.556 | — | — | — | 3508.296 | 3518.835 | 0 | 1 | 1 | pass |
| answer | ja-JP | 279.246 | — | — | — | 6686.494 | 6700.967 | 0 | 1 | 1 | pass |
| scroll | en-US | 219.539 | 1187.782 | 1667.068 | 1802.381 | — | 2552.603 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 418.091 | 2230.966 | 2506.55 | 2716.168 | — | 3490.193 | 0 | 0 | 0 | pass |
| find | en-US | 221.867 | 1102.57 | 1374.211 | 1517.073 | — | 2206.258 | 0 | 0 | 0 | pass |
| find | ja-JP | 301.968 | 1211.183 | 1480.711 | 1615.025 | — | 2289.098 | 0 | 0 | 0 | pass |
| click | en-US | 303.573 | — | — | — | — | 1553.438 | 1 | 0 | 1 | fail |
| click | ja-JP | 289.285 | — | — | — | — | 1743.249 | 1 | 0 | 1 | fail |
| exact-label click | en-US | 201.474 | 1101.405 | 1618.336 | 1836.764 | — | 2495.613 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 331.351 | 1086.494 | 1608.696 | 1822.753 | — | 2481.51 | 0 | 0 | 0 | pass |

- decision_failed

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 3508.296 / 6686.494 | 2120 | Freefall stub · speech end to answer |
| scroll | 1802.381 / 2716.168 | 878 | Freefall stub · speech end to action |
| scroll | 1802.381 / 2716.168 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1517.073 / 1615.025 | 2088 | Freefall stub · speech end to action |
| click | — / — | 2454 | Freefall stub · speech end to action |
| exact-label click | 1836.764 / 1822.753 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
