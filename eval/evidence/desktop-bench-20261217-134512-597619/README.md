# hrns desktop voice · offline · 2026-12-17T13:45:12.597619+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 451411de661bb9dc5d42e6933b71aeaa11918729 (working tree build)
Binary SHA-256 `86ed2e3ecf051f745809ef18c53df6acaf73f5a92e9a9f8a7d4d2186ff392393`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 234.839 | 755.214 | 1533.188 | 1649.195 | — | 3508.141 | 2 | 0 | 2 | pass |
| search | ja-JP | 354.485 | 863.722 | 1646.643 | 1766.95 | — | 3650.183 | 2 | 0 | 2 | pass |
| answer | en-US | 189.072 | — | — | — | 663.292 | 674.918 | 0 | 1 | 0 | pass |
| answer | ja-JP | 228.963 | — | — | — | 786.843 | 798.068 | 0 | 1 | 0 | pass |
| scroll | en-US | 157.412 | 687.448 | 1473.845 | 1610.466 | — | 2083.332 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 234.888 | 885.302 | 1154.46 | 1288.01 | — | 2050.156 | 0 | 0 | 0 | pass |
| find | en-US | — | — | — | — | — | — | — | — | — | fail |
| find | ja-JP | 242.93 | — | — | — | — | 630.104 | 0 | 0 | 0 | fail |
| click | en-US | 225.155 | 765.116 | 1547.075 | 1764.018 | — | 2447.196 | 2 | 0 | 2 | pass |
| click | ja-JP | 284.387 | 762.112 | 1544.556 | 1764.237 | — | 2449.419 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 164.568 | 691.207 | 1475.621 | 1695.911 | — | 2309.984 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 476.273 | 937.625 | 1722.256 | 1942.61 | — | 2577.487 | 0 | 0 | 0 | pass |

- TimeoutError during voice or fixture wait

- interrupted_by_user

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1649.195 / 1766.95 | 2058 | Freefall stub · speech end to action |
| answer | 663.292 / 786.843 | 2120 | Freefall stub · speech end to answer |
| scroll | 1610.466 / 1288.01 | 878 | Freefall stub · speech end to action |
| scroll | 1610.466 / 1288.01 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | — / — | 2088 | Freefall stub · speech end to action |
| click | 1764.018 / 1764.237 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1695.911 / 1942.61 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
