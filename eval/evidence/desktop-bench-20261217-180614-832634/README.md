# hrns desktop voice · live · 2026-12-17T18:06:14.832634+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · e69282a57f1f1fb534da7bbb3cd5c78ef0b401dc (working tree build)
Binary SHA-256 `8b311c1d7115b7cd80ea425ff1bc4a165b66fdcb806780d385ae53a70e7e973c`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 316.026 | 4957.953 | — | — | — | 4972.05 | 1 | 1 | 0 | fail |
| search | ja-JP | 362.011 | 5281.749 | — | — | — | 5293.437 | 1 | 1 | 0 | fail |
| answer | en-US | 190.034 | — | — | — | 3345.223 | 3358.273 | 0 | 1 | 0 | pass |
| answer | ja-JP | 224.413 | — | — | — | — | 4381.976 | 0 | 1 | 0 | fail |
| scroll | en-US | 176.315 | 832.066 | 1482.754 | 1628.64 | — | 2100.258 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 238.324 | 967.419 | 1239.933 | 1383.141 | — | 2033.001 | 0 | 0 | 0 | pass |
| find | en-US | 194.393 | 853.871 | 1126.364 | 1262.103 | — | 1889.888 | 0 | 0 | 0 | pass |
| find | ja-JP | 247.828 | 930.325 | 1199.135 | 1344.359 | — | 2005.9 | 0 | 0 | 0 | pass |
| click | en-US | 229.684 | 1494.865 | 2032.735 | 2251.055 | — | 3429.158 | 2 | 0 | 2 | pass |
| click | ja-JP | 218.438 | 1443.816 | 1984.503 | 2200.021 | — | 3521.855 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 179.813 | 839.654 | 1355.1 | 1576.633 | — | 2218.22 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 286.265 | 912.308 | 1426.285 | 1642.811 | — | 2288.446 | 0 | 0 | 0 | pass |

- actor_failed

- confirmation_required

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 3345.223 / — | 2120 | Freefall stub · speech end to answer |
| scroll | 1628.64 / 1383.141 | 878 | Freefall stub · speech end to action |
| scroll | 1628.64 / 1383.141 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1262.103 / 1344.359 | 2088 | Freefall stub · speech end to action |
| click | 2251.055 / 2200.021 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1576.633 / 1642.811 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
