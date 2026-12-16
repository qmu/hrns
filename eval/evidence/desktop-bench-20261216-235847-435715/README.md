# hrns desktop voice · offline · 2026-12-16T23:58:47.435715+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 1b1fa68d4b57db62bb09987150c3fdf7d75c40f9 (working tree build)
Binary SHA-256 `a14d04f034cdb884de7cebe1e88662f7e18feb1a3e386d0e2a33909cf553abc3`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback, pointer and answer measure AppKit draw acknowledgements, not physical refresh or audible speech. Action is the first successful AX dispatch or posted key pair. Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Target | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 521.263 | 1245.593 | — | — | — | 1623.271 | 1 | 1 | 1 | fail |
| search | ja-JP | 361.739 | 662.135 | — | — | — | 905.583 | 1 | 1 | 1 | fail |
| answer | en-US | 199.565 | 452.789 | — | — | 716.023 | 726.463 | 0 | 1 | 1 | pass |
| answer | ja-JP | 241.115 | 534.65 | — | — | 767.968 | 777.579 | 0 | 1 | 1 | pass |
| scroll | en-US | 164.06 | 462.25 | 693.435 | 725.954 | — | 1196.116 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 330.707 | 663.824 | 871.567 | 912.864 | — | 1530.087 | 0 | 0 | 0 | pass |
| find | en-US | 185.237 | 511.694 | 748.362 | 777.713 | — | 1047.174 | 0 | 0 | 0 | fail |
| find | ja-JP | 250.719 | 535.982 | 735.295 | 761.11 | — | 1503.4 | 0 | 0 | 0 | pass |
| click | en-US | 226.384 | 552.186 | — | — | — | 780.096 | 1 | 1 | 1 | fail |
| click | ja-JP | 207.905 | 565.457 | — | — | — | 782.493 | 1 | 1 | 1 | fail |
| exact-label click | en-US | 170.695 | 443.102 | — | — | — | 667.289 | 1 | 0 | 1 | fail |
| exact-label click | ja-JP | 317.489 | 982.155 | — | — | — | 1409.06 | 1 | 0 | 1 | fail |

- decision_unavailable

- interrupted_by_user

- invalid_target

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 716.023 / 767.968 | 2120 | Freefall stub · speech end to answer |
| scroll | 725.954 / 912.864 | 878 | Freefall stub · speech end to action |
| scroll | 725.954 / 912.864 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 777.713 / 761.11 | 2088 | Freefall stub · speech end to action |
| click | — / — | 2454 | Freefall stub · speech end to action |
| exact-label click | — / — | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
