# hrns desktop voice · live · 2026-12-17T03:05:38.252972+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 4c6942e6d46e36786b4c03be97fb0445c14793ca (working tree build)
Binary SHA-256 `9b285cf2d07ce11f7cd63ac43ca2d830409e6a3554f7683814beae874ef58cc6`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 218.054 | — | — | — | — | — | — | — | — | fail |
| search | ja-JP | 781.472 | — | — | — | — | — | — | — | — | fail |
| answer | en-US | 196.687 | — | — | — | — | 6051.319 | 0 | 1 | 0 | fail |
| answer | ja-JP | 228.77 | — | — | — | 3724.24 | 3741.324 | 0 | 1 | 0 | pass |
| scroll | en-US | 247.94 | 1190.002 | 1462.48 | 1598.022 | — | 2261.87 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 286.711 | 1128.377 | 1405.125 | 1553.605 | — | 2074.711 | 0 | 0 | 0 | pass |
| find | en-US | 373.248 | 1149.116 | 1415.701 | 1549.213 | — | 2276.472 | 0 | 0 | 0 | pass |
| find | ja-JP | 317.228 | 1166.529 | 1433.138 | 1565.442 | — | 2249.293 | 0 | 0 | 0 | pass |
| click | en-US | 219.215 | 1072.989 | 1597.161 | 1810.73 | — | 3411.201 | 2 | 0 | 2 | pass |
| click | ja-JP | 224.042 | — | — | — | — | — | — | — | — | fail |
| exact-label click | en-US | 769.057 | 2338.566 | 2860.154 | 3074.775 | — | 3919.385 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 398.98 | 2331.102 | 2859.293 | 3077.113 | — | 3810.923 | 0 | 0 | 0 | pass |

- TimeoutError during voice or fixture wait

- actor_failed

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | — / 3724.24 | 2120 | Freefall stub · speech end to answer |
| scroll | 1598.022 / 1553.605 | 878 | Freefall stub · speech end to action |
| scroll | 1598.022 / 1553.605 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1549.213 / 1565.442 | 2088 | Freefall stub · speech end to action |
| click | 1810.73 / — | 2454 | Freefall stub · speech end to action |
| exact-label click | 3074.775 / 3077.113 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
