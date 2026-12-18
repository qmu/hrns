# hrns desktop voice v3 · background · offline · 2026-12-18T11:01:04.064254+09:00

Background v3 trials require an inactive fixture and an uninterrupted frontmost canary. Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · ff743e28cc53246c687376c3b6f510ff06f578db (working tree build)
Binary SHA-256 `108e2753ba0f647b74937e8e60c7188021b639eb07a93b4b3810d56c6cd961e7`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L1-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L1-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L1-2 | en-US | 240.568 | 857.593 | 1450.522 | 1677.644 | — | 2245.759 | 2 | 0 | 2 | fail |
| L1-2 | ja-JP | 349.642 | 939.663 | 1529.291 | 1758.722 | — | 2296.341 | 2 | 0 | 2 | fail |
| L1-3 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L1-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L1-4 | en-US | 211.64 | 872.803 | 1487.256 | 1623.565 | — | 2472.31 | 0 | 0 | 0 | fail |
| L1-4 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L1-5 | en-US | 248.719 | — | — | — | 836.456 | 848.462 | 0 | 1 | 0 | fail |
| L1-5 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L1-6 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L1-6 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L2-1 | en-US | 352.49 | 976.259 | 1571.217 | 1698.467 | — | 4719.934 | 2 | 0 | 2 | fail |
| L2-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L2-2 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L2-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L2-3 | en-US | 322.412 | 949.069 | 1513.277 | 1637.182 | — | 3741.506 | 4 | 0 | 0 | fail |
| L2-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L2-4 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L2-4 | ja-JP | 346.849 | 952.12 | 1534.457 | 1654.882 | — | 2511.733 | 3 | 0 | 0 | fail |
| L2-5 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L2-5 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L2-6 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L2-6 | ja-JP | — | — | — | — | — | — | — | — | — | fail |

- TimeoutError during voice or fixture wait

- coexistence_violation

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| L1-1 | — / — | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| L1-2 | 1677.644 / 1758.722 | 2454 | Freefall stub · speech end to action |
| L1-3 | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| L1-4 | 1623.565 / — | 2088 | Freefall stub · speech end to action |
| L1-5 | 836.456 / — | 2120 | Freefall stub · speech end to answer |
| L1-6 | — / — | 2058 | Freefall stub · speech end to action |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
