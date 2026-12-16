# hrns desktop voice · live · 2026-12-17T03:38:28.831978+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 707901b618559dc3ec056be8dbce646067be4f51 (working tree build)
Binary SHA-256 `ed30051f92213c50581d44499866a8f1970255bb2bc461be8b28102c9558b3b8`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 215.612 | — | — | — | — | — | — | — | — | fail |
| search | ja-JP | 281.477 | — | — | — | — | — | — | — | — | fail |
| answer | en-US | 215.782 | — | — | — | 3881.816 | 3893.853 | 0 | 1 | 0 | pass |
| answer | ja-JP | 205.988 | — | — | — | 4907.517 | 4919.964 | 0 | 1 | 0 | pass |
| scroll | en-US | 184.421 | 786.063 | 1055.2 | 1188.489 | — | 1811.507 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 221.833 | 860.152 | 1129.341 | 1260.589 | — | 1885.039 | 0 | 0 | 0 | pass |
| find | en-US | 181.482 | 769.534 | 1038.674 | 1175.537 | — | 1823.416 | 0 | 0 | 0 | pass |
| find | ja-JP | 223.691 | 880.64 | 1147.542 | 1282.469 | — | 1942.453 | 0 | 0 | 0 | pass |
| click | en-US | 217.289 | 1182.182 | 1717.398 | 1932.424 | — | 3518.088 | 2 | 0 | 2 | pass |
| click | ja-JP | 229.992 | — | — | — | — | — | — | — | — | fail |
| exact-label click | en-US | 192.474 | 761.723 | 1275.958 | 1489.039 | — | 2122.265 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 262.572 | 854.45 | 1368.584 | 1583.108 | — | 2229.388 | 0 | 0 | 0 | pass |

- TimeoutError during voice or fixture wait (click ja-JP) step 1 in_progress A ttfb_ms=258 total_ms=258

- TimeoutError during voice or fixture wait (search en-US) step 1 in_progress A ttfb_ms=333 total_ms=333 actor ttfb_ms=2473 total_ms=2528 actor_gate ttfb_ms=143 total_ms=143

- TimeoutError during voice or fixture wait (search ja-JP) step 1 in_progress A ttfb_ms=126 total_ms=126 actor ttfb_ms=2825 total_ms=2883 actor_gate ttfb_ms=267 total_ms=267

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 3881.816 / 4907.517 | 2120 | Freefall stub · speech end to answer |
| scroll | 1188.489 / 1260.589 | 878 | Freefall stub · speech end to action |
| scroll | 1188.489 / 1260.589 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1175.537 / 1282.469 | 2088 | Freefall stub · speech end to action |
| click | 1932.424 / — | 2454 | Freefall stub · speech end to action |
| exact-label click | 1489.039 / 1583.108 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
