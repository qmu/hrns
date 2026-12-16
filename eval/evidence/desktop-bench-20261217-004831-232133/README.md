# hrns desktop voice · live · 2026-12-17T00:48:31.232133+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · dd74f0014b2aed2faa7d32bf67cde113980da895 (working tree build)
Binary SHA-256 `0208321df9fc58d20446537b06903a1219347761c8a6de07f1bfb7136b63f481`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 204.263 | 12899.538 | 19934.097 | 20051.094 | — | 89466.589 | 5 | 1 | 6 | pass |
| search | ja-JP | 284.592 | 9857.345 | 15608.418 | 15722.144 | — | 36463.796 | 5 | 1 | 6 | pass |
| answer | en-US | 216.73 | — | — | — | 3460.804 | 3471.013 | 0 | 1 | 1 | pass |
| answer | ja-JP | 212.963 | — | — | — | 6995.865 | 7006.409 | 0 | 1 | 1 | pass |
| scroll | en-US | 171.625 | — | — | — | — | — | 0 | 0 | — | fail |
| scroll | ja-JP | 222.805 | — | — | — | — | — | 0 | 0 | — | fail |
| find | en-US | 172.029 | — | — | — | — | — | 0 | 0 | — | fail |
| find | ja-JP | 223.692 | — | — | — | — | — | 0 | 0 | — | fail |
| click | en-US | 216.523 | 8718.147 | 9235.768 | 9453.702 | — | 17097.687 | 2 | 0 | 3 | fail |
| click | ja-JP | 215.669 | 7482.55 | 7996.597 | 8215.321 | — | 16405.711 | 2 | 0 | 3 | pass |
| exact-label click | en-US | 192.396 | 775.871 | 1289.484 | 1509.027 | — | 2159.958 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 254.811 | 850.143 | 1365.42 | 1582.446 | — | 2229.03 | 0 | 0 | 0 | pass |

- decision_failed

- drive_disabled

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 20051.094 / 15722.144 | 2058 | Freefall stub · speech end to action |
| answer | 3460.804 / 6995.865 | 2120 | Freefall stub · speech end to answer |
| scroll | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | — / — | 2088 | Freefall stub · speech end to action |
| click | 9453.702 / 8215.321 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1509.027 / 1582.446 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
