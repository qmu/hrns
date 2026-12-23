# hrns desktop text v4 · background · offline · vm · 2026-12-23T09:16:07.078135+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 2279.905 | 2297.108 | 2524.106 | — | 16195.727 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 4756.97 | 4801.342 | 5384.357 | — | 17647.12 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1499.818 | 1502.243 | 1661.2 | — | 5031.109 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1252.686 | 1255.22 | 1407.445 | — | 4688.404 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 751.969 | 760.936 | 896.286 | — | 4820.794 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 576.68 | 582.625 | 724.205 | — | 4424.914 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 581.191 | 641.335 | 797.933 | — | 10046.949 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 625.665 | 662.049 | 810.353 | — | 6625.689 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 950.548 | 956.753 | 1100.021 | — | 2768.373 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 751.152 | 757.642 | 894.509 | — | 2843.856 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
