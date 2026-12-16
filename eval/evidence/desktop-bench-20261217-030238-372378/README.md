# hrns desktop voice · offline · 2026-12-17T03:02:38.372378+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 4c6942e6d46e36786b4c03be97fb0445c14793ca (working tree build)
Binary SHA-256 `9b285cf2d07ce11f7cd63ac43ca2d830409e6a3554f7683814beae874ef58cc6`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 243.557 | 727.307 | 1328.048 | 1443.647 | — | 3285.613 | 2 | 0 | 2 | fail |
| search | ja-JP | 361.578 | 846.42 | 1450.885 | 1568.253 | — | 3394.174 | 2 | 0 | 2 | fail |
| answer | en-US | 208.394 | — | — | — | 775.461 | 783.751 | 0 | 1 | 0 | pass |
| answer | ja-JP | 235.6 | — | — | — | 767.077 | 775.463 | 0 | 1 | 0 | pass |
| scroll | en-US | 172.616 | 753.794 | 1362.932 | 1499.946 | — | 2112.835 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 260.008 | 1164.517 | 1432.153 | 1610.952 | — | 2252.924 | 0 | 0 | 0 | pass |
| find | en-US | 235.625 | 824.984 | 1100.823 | 1241.421 | — | 1956.853 | 0 | 0 | 0 | pass |
| find | ja-JP | 253.919 | 770.655 | 1038.371 | 1170.102 | — | 1810.753 | 0 | 0 | 0 | pass |
| click | en-US | 225.725 | 773.274 | 1291.751 | 1506.714 | — | 2126.445 | 2 | 0 | 2 | fail |
| click | ja-JP | 215.634 | 770.762 | 1284.712 | 1500.469 | — | 2137.64 | 2 | 0 | 2 | fail |
| exact-label click | en-US | 183.888 | 686.599 | 1200.256 | 1415.544 | — | 2057.391 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 307.508 | 913.634 | 1427.872 | 1642.933 | — | 2272.038 | 0 | 0 | 0 | pass |

- decision_unavailable

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1443.647 / 1568.253 | 2058 | Freefall stub · speech end to action |
| answer | 775.461 / 767.077 | 2120 | Freefall stub · speech end to answer |
| scroll | 1499.946 / 1610.952 | 878 | Freefall stub · speech end to action |
| scroll | 1499.946 / 1610.952 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1241.421 / 1170.102 | 2088 | Freefall stub · speech end to action |
| click | 1506.714 / 1500.469 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1415.544 / 1642.933 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
