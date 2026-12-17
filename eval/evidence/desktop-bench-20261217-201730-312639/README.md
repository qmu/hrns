# hrns desktop voice · live · 2026-12-17T20:17:30.312639+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 49693d378767fde9fc8b0fbd9ca790b6bb7a3507 (working tree build)
Binary SHA-256 `1dd97a617fbb9b4bade21b3a20147adc66288081f9f5c58a8c3319d4a0c33434`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 425.585 | 1906.043 | — | — | — | 2267.938 | 2 | 0 | 0 | fail |
| search | ja-JP | 1123.501 | 8518.059 | — | — | — | 8534.567 | 1 | 1 | 0 | fail |
| answer | en-US | 528.602 | — | — | — | 5794.975 | 5817.511 | 0 | 1 | 0 | pass |
| answer | ja-JP | 405.363 | — | — | — | 5139.07 | 5165.964 | 0 | 1 | 0 | pass |
| scroll | en-US | 235.368 | — | — | — | — | 1621.736 | 0 | 0 | 0 | fail |
| scroll | ja-JP | 239.83 | 997.862 | 1797.167 | 1937.863 | — | 2578.128 | 0 | 0 | 0 | pass |
| find | en-US | 199.085 | 947.633 | 1236.044 | 1376.539 | — | 2080.118 | 0 | 0 | 0 | pass |
| find | ja-JP | 255.508 | 938.388 | 1734.199 | 1864.662 | — | 2654.193 | 0 | 0 | 0 | pass |
| click | en-US | 288.242 | 1479.012 | 2005.565 | 2226.676 | — | 3564.676 | 2 | 0 | 2 | pass |
| click | ja-JP | 698.068 | 3236.554 | 3921.195 | 4143.67 | — | 5773.502 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 391.178 | 1483.869 | 2269.427 | 2488.086 | — | 3207.17 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 433.965 | 1530.914 | 2328.543 | 2548.943 | — | 3182.926 | 0 | 0 | 0 | pass |

- confirmation_required

- interrupted_by_user

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 5794.975 / 5139.07 | 2120 | Freefall stub · speech end to answer |
| scroll | — / 1937.863 | 878 | Freefall stub · speech end to action |
| scroll | — / 1937.863 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1376.539 / 1864.662 | 2088 | Freefall stub · speech end to action |
| click | 2226.676 / 4143.67 | 2454 | Freefall stub · speech end to action |
| exact-label click | 2488.086 / 2548.943 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
