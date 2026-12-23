# hrns desktop text v4 · background · live · vm · 2026-12-23T18:42:27.539205+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 18709.506 | 19132.62 | 19303.789 | — | 43511.04 | 9 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | 19972.225 | 20397.717 | 20552.083 | — | 46566.436 | 8 | 1 | 2 | fail | True | False |
| L5-2 | en-US | — | 20520.375 | 20812.904 | 20970.073 | — | 32982.829 | 5 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 18617.145 | 18904.566 | 19067.322 | — | 33639.044 | 7 | 1 | 3 | pass | True | False |
| L5-3 | en-US | — | 6635.117 | 7084.017 | 7236.492 | — | 40557.212 | 8 | 1 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 9960.441 | 10410.443 | 10543.916 | — | 39080.53 | 6 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-4 | ja-JP | — | 3407.129 | 5554.446 | 5710.421 | — | 36866.655 | 3 | 4 | 3 | fail | False | False |
| L5-5 | en-US | — | 8247.129 | 8580.646 | 8722.507 | — | 25456.547 | 7 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 14573.745 | 14901.517 | 15065.067 | — | 56668.468 | 9 | 1 | 1 | pass | True | False |

State success 7/9 measured. Verifier rejected 1/7 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L5-4 en-US) step 1 continue A ttfb_ms=772 total_ms=2643 actor_gate ttfb_ms=1405 total_ms=1410, step 2 continue A ttfb_ms=889 total_ms=2046 A_reask ttfb_ms=1431 total_ms=3061 actor_gate ttfb_ms=17339 total_ms=17340 actor_gate_reask ttfb_ms=8895 total_ms=8896, step 3 continue A ttfb_ms=1283 total_ms=5288 actor_gate ttfb_ms=1921 total_ms=1921, step 4 continue A ttfb_ms=793 total_ms=2151 actor_gate ttfb_ms=2456 total_ms=2456, step 5 continue A ttfb_ms=1343 total_ms=1782 B ttfb_ms=17282 total_ms=17285 B_reask ttfb_ms=11254 total_ms=11258 actor_gate ttfb_ms=3140 total_ms=3145, step 6 in_progress pending A

- completion_unconfirmed

- confirmation_required

- step_limit
