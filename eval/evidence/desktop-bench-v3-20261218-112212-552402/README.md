# hrns desktop voice v3 · background · offline · 2026-12-18T11:22:12.552402+09:00

Background v3 trials require an inactive fixture, no session-wide synthetic input and an unchanged pasteboard (the canary watches without taking the front). Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · ff743e28cc53246c687376c3b6f510ff06f578db (working tree build)
Binary SHA-256 `fdf3aeacb1d737cfe5715ab9a04342341131fa8c6042a8e8ca52a7958ac3b52f`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L1-1 | en-US | 260.272 | 885.619 | 1675.829 | 1906.18 | — | 2517.433 | 0 | 0 | 0 | pass |
| L1-1 | ja-JP | 393.165 | 1002.056 | 1788.176 | 2026.934 | — | 2625.402 | 0 | 0 | 0 | pass |
| L1-2 | en-US | 249.527 | 927.589 | 1718.933 | 1959.179 | — | 2615.648 | 2 | 0 | 2 | pass |
| L1-2 | ja-JP | 260.932 | 929.178 | 1717.434 | 1945.845 | — | 2621.533 | 2 | 0 | 2 | pass |
| L1-3 | en-US | 201.959 | 789.923 | 1582.331 | 1717.088 | — | 2328.675 | 0 | 0 | 0 | pass |
| L1-3 | ja-JP | 289.802 | 875.866 | 1660.155 | 1797.354 | — | 2412.34 | 0 | 0 | 0 | pass |
| L1-4 | en-US | 221.741 | 927.335 | 1715.438 | 1856.74 | — | 2655.394 | 0 | 0 | 0 | pass |
| L1-4 | ja-JP | 274.436 | 909.046 | 1697.047 | 1830.725 | — | 2735.395 | 0 | 0 | 0 | pass |
| L1-5 | en-US | 234.247 | — | — | — | 900.241 | 918.337 | 0 | 1 | 0 | pass |
| L1-5 | ja-JP | 351.63 | — | — | — | — | 991.46 | 1 | 0 | 0 | fail |
| L1-6 | en-US | 194.354 | 887.424 | 1681.663 | 1832.117 | — | 4013.552 | 2 | 0 | 2 | pass |
| L1-6 | ja-JP | 243.598 | 905.352 | 1692.725 | 1833.46 | — | 3983.533 | 2 | 0 | 2 | pass |
| L2-1 | en-US | 371.572 | 1008.732 | 1796.348 | 1920.358 | — | 5266.582 | 2 | 0 | 2 | pass |
| L2-1 | ja-JP | 404.659 | 1135.733 | 1921.404 | 2045.263 | — | 5518.877 | 2 | 0 | 2 | pass |
| L2-2 | en-US | 304.426 | 1018.036 | 1807.43 | 1940.272 | — | 4233.429 | 4 | 0 | 2 | pass |
| L2-2 | ja-JP | 438.375 | 1107.498 | 1895.324 | 2022.949 | — | 4271.373 | 4 | 0 | 2 | pass |
| L2-3 | en-US | 348.418 | 978.557 | 1766.998 | 1901.736 | — | 4013.665 | 4 | 0 | 0 | pass |
| L2-3 | ja-JP | 280.775 | 903.614 | 1691.646 | 1821.129 | — | 3894.38 | 4 | 0 | 0 | pass |
| L2-4 | en-US | 489.229 | 1273.989 | 2061.397 | 2190.717 | — | 3059.53 | 3 | 0 | 0 | pass |
| L2-4 | ja-JP | 350.613 | 1026.26 | 1819.217 | 1953.9 | — | 2906.222 | 3 | 0 | 0 | pass |
| L2-5 | en-US | 316.178 | 1028.632 | 1821.514 | 1958.274 | — | 4134.627 | 2 | 0 | 2 | pass |
| L2-5 | ja-JP | 312.707 | 1020.031 | 1816.853 | 1939.928 | — | 4055.877 | 2 | 0 | 2 | pass |
| L2-6 | en-US | 244.71 | 895.583 | — | — | — | 907.99 | 1 | 0 | 0 | pass |
| L2-6 | ja-JP | 237.483 | 922.476 | — | — | — | 934.664 | 1 | 0 | 0 | pass |

- decision_failed

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| L1-1 | 1906.18 / 2026.934 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| L1-2 | 1959.179 / 1945.845 | 2454 | Freefall stub · speech end to action |
| L1-3 | 1717.088 / 1797.354 | 878 | Freefall stub · speech end to action |
| scroll | 1717.088 / 1797.354 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| L1-4 | 1856.74 / 1830.725 | 2088 | Freefall stub · speech end to action |
| L1-5 | 900.241 / — | 2120 | Freefall stub · speech end to answer |
| L1-6 | 1832.117 / 1833.46 | 2058 | Freefall stub · speech end to action |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
