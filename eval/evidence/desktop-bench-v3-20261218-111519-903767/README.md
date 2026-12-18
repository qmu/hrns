# hrns desktop voice v3 · background · offline · 2026-12-18T11:15:19.903767+09:00

Background v3 trials require an inactive fixture, no session-wide synthetic input and an unchanged pasteboard (the canary watches without taking the front). Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · ff743e28cc53246c687376c3b6f510ff06f578db (working tree build)
Binary SHA-256 `108e2753ba0f647b74937e8e60c7188021b639eb07a93b4b3810d56c6cd961e7`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L1-1 | en-US | 198.699 | 717.344 | 1311.933 | 1537.903 | — | 2093.991 | 0 | 0 | 0 | pass |
| L1-1 | ja-JP | 278.318 | 803.162 | 1398.276 | 1635.94 | — | 2248.029 | 0 | 0 | 0 | pass |
| L1-2 | en-US | 248.581 | 855.33 | 1446.353 | 1669.096 | — | 2302.336 | 2 | 0 | 2 | pass |
| L1-2 | ja-JP | 255.429 | 3312.962 | 4153.998 | 4450.274 | — | 5067.96 | 2 | 0 | 2 | fail |
| L1-3 | en-US | 182.634 | 784.051 | 1568.914 | — | — | 1713.642 | 0 | 0 | 0 | fail |
| L1-3 | ja-JP | 222.499 | 889.068 | 1673.418 | — | — | 1822.442 | 0 | 0 | 0 | fail |
| L1-4 | en-US | 200.797 | 896.976 | 1686.87 | 1833.32 | — | 2592.211 | 0 | 0 | 0 | pass |
| L1-4 | ja-JP | 234.455 | 898.967 | 1685.203 | 1816.181 | — | 2709.291 | 0 | 0 | 0 | pass |
| L1-5 | en-US | 344.108 | — | — | — | 976.978 | 989.471 | 0 | 1 | 0 | pass |
| L1-5 | ja-JP | 287.128 | — | — | — | — | 862.029 | 1 | 0 | 0 | fail |
| L1-6 | en-US | 181.891 | 851.557 | 1641.011 | 1778.25 | — | 3853.47 | 2 | 0 | 2 | pass |
| L1-6 | ja-JP | 213.088 | 877.863 | 1669.024 | 1797.91 | — | 3840.471 | 2 | 0 | 2 | pass |
| L2-1 | en-US | 332.421 | 1014.255 | 1805.981 | 1930.302 | — | 5237.536 | 2 | 0 | 2 | pass |
| L2-1 | ja-JP | 337.682 | 1029.653 | 1815.922 | 1941.374 | — | 5201.889 | 2 | 0 | 2 | pass |
| L2-2 | en-US | 323.826 | 998.555 | 1787.256 | 1911.733 | — | 4124.184 | 4 | 0 | 2 | pass |
| L2-2 | ja-JP | 386.896 | 1009.015 | 1794.309 | 1931.028 | — | 4120.532 | 4 | 0 | 2 | pass |
| L2-3 | en-US | 290.377 | 907.549 | 1698.276 | 1821.422 | — | 3866.126 | 4 | 0 | 0 | pass |
| L2-3 | ja-JP | 273.22 | 906.273 | 1693.792 | 1818.402 | — | 3923.02 | 4 | 0 | 0 | pass |
| L2-4 | en-US | 273.438 | 912.64 | 1701.937 | 1828.01 | — | 2781.04 | 3 | 0 | 0 | pass |
| L2-4 | ja-JP | 289.109 | 1024.522 | 1811.83 | 1938.5 | — | 2692.837 | 3 | 0 | 0 | pass |
| L2-5 | en-US | 282.548 | 893.974 | 1683.43 | 1808.087 | — | 3852.433 | 2 | 0 | 2 | pass |
| L2-5 | ja-JP | 296.802 | 902.495 | 1686.471 | 1810.557 | — | 3817.5 | 2 | 0 | 2 | pass |
| L2-6 | en-US | 230.485 | 883.034 | — | — | — | 896.104 | 1 | 0 | 0 | pass |
| L2-6 | ja-JP | 232.075 | 910.352 | — | — | — | 923.445 | 1 | 0 | 0 | pass |

- coexistence_violation

- decision_failed

- invalid_target

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| L1-1 | 1537.903 / 1635.94 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| L1-2 | 1669.096 / 4450.274 | 2454 | Freefall stub · speech end to action |
| L1-3 | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| L1-4 | 1833.32 / 1816.181 | 2088 | Freefall stub · speech end to action |
| L1-5 | 976.978 / — | 2120 | Freefall stub · speech end to answer |
| L1-6 | 1778.25 / 1797.91 | 2058 | Freefall stub · speech end to action |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
