# hrns desktop voice · offline · 2026-12-17T03:04:23.756522+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 4c6942e6d46e36786b4c03be97fb0445c14793ca (working tree build)
Binary SHA-256 `9b285cf2d07ce11f7cd63ac43ca2d830409e6a3554f7683814beae874ef58cc6`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 239.643 | 760.468 | 1017.264 | 1134.885 | — | 1664.64 | 2 | 0 | 0 | fail |
| search | ja-JP | 272.655 | 741.084 | 998.451 | 1118.552 | — | 3083.418 | 2 | 0 | 2 | pass |
| answer | en-US | 198.907 | — | — | — | 671.32 | 684.711 | 0 | 1 | 0 | pass |
| answer | ja-JP | 213.009 | — | — | — | 766.186 | 776.539 | 0 | 1 | 0 | pass |
| scroll | en-US | 171.045 | 859.926 | 1127.639 | 1258.234 | — | 1964.838 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 206.389 | 782.835 | 1050.822 | 1183.788 | — | 1829.3 | 0 | 0 | 0 | pass |
| find | en-US | 182.719 | 721.656 | 989.71 | 1137.073 | — | 1816.294 | 0 | 0 | 0 | pass |
| find | ja-JP | 235.825 | 760.727 | 1030.83 | 1165.45 | — | 1856.081 | 0 | 0 | 0 | pass |
| click | en-US | 271.395 | 765.381 | 1283.137 | 1501.348 | — | 2145.678 | 2 | 0 | 2 | pass |
| click | ja-JP | 222.82 | 757.637 | 1273.046 | 1487.555 | — | 2122.134 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 167.18 | 718.799 | 1232.948 | 1452.265 | — | 2064.971 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 271.3 | 786.573 | 1307.798 | 1524.584 | — | 2164.627 | 0 | 0 | 0 | pass |

- decision_failed

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1134.885 / 1118.552 | 2058 | Freefall stub · speech end to action |
| answer | 671.32 / 766.186 | 2120 | Freefall stub · speech end to answer |
| scroll | 1258.234 / 1183.788 | 878 | Freefall stub · speech end to action |
| scroll | 1258.234 / 1183.788 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1137.073 / 1165.45 | 2088 | Freefall stub · speech end to action |
| click | 1501.348 / 1487.555 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1452.265 / 1524.584 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
