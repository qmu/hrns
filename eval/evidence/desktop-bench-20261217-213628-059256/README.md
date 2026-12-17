# hrns desktop voice v2 · background · offline · 2026-12-17T21:36:28.059256+09:00

Background trials require an inactive fixture and AX-only dispatch. Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 7e7e8ed5385e2dacfd2c441eded60a4dffd953d7 (working tree build)
Binary SHA-256 `0de890b7af5fa90a9c12ccddfb053f5faf0bbe651eaa04c1dbfcc0b61883e6ba`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 498.313 | 1066.627 | 1731.482 | 1846.666 | — | 3588.161 | 2 | 0 | 2 | pass |
| search | ja-JP | 357.654 | 986.522 | 1643.354 | 1760.737 | — | 3533.603 | 2 | 0 | 2 | pass |
| answer | en-US | 196.264 | — | — | — | 808.105 | 819.144 | 0 | 1 | 0 | pass |
| answer | ja-JP | 250.836 | — | — | — | 933.854 | 944.815 | 0 | 1 | 0 | pass |
| scroll | en-US | 175.932 | 751.046 | 1394.057 | 1523.641 | — | 2247.437 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 271.589 | 843.798 | 1487.007 | 1612.881 | — | 2124.272 | 0 | 0 | 0 | pass |
| find | en-US | 189.243 | 793.721 | 1443.039 | 1574.769 | — | 2096.837 | 0 | 0 | 0 | pass |
| find | ja-JP | 246.175 | 899.949 | 1544.446 | 1670.402 | — | 2216.539 | 0 | 0 | 0 | pass |
| click | en-US | 236.667 | 886.514 | 1576.464 | 1794.005 | — | 2350.634 | 2 | 0 | 2 | pass |
| click | ja-JP | 257.921 | 964.469 | 1655.371 | 1872.344 | — | 2458.124 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 216.721 | 954.499 | 1648.731 | 1868.708 | — | 2351.907 | 0 | 0 | 0 | fail |
| exact-label click | ja-JP | 490.077 | 1354.305 | 2044.326 | 2263.544 | — | 2769.568 | 0 | 0 | 0 | pass |

- observation_failed

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1846.666 / 1760.737 | 2058 | Freefall stub · speech end to action |
| answer | 808.105 / 933.854 | 2120 | Freefall stub · speech end to answer |
| scroll | 1523.641 / 1612.881 | 878 | Freefall stub · speech end to action |
| scroll | 1523.641 / 1612.881 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1574.769 / 1670.402 | 2088 | Freefall stub · speech end to action |
| click | 1794.005 / 1872.344 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1868.708 / 2263.544 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
