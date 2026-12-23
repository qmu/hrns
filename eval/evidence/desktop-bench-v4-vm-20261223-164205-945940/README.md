# hrns desktop text v4 · background · offline · vm · 2026-12-23T07:42:36.547775+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 564af4188cb1c7bb6e13a915225f80fcf598f80d
Binary SHA-256 `09123df292f08a8a563d27ebacfa6211ad5b906cdf9255b236a040c93ede9cca`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1057.032 | 1070.575 | 1265.511 | — | 12176.078 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1255.84 | 1271.939 | 1471.172 | — | 11153.35 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1312.666 | 1315.272 | 1524.217 | — | 4843.128 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1243.0 | 1245.315 | 1406.692 | — | 4637.247 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 736.126 | 743.334 | 886.18 | — | 4804.768 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 650.291 | 656.985 | 793.555 | — | 4423.429 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 503.423 | 538.242 | 683.463 | — | 7614.207 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 528.262 | 573.003 | 727.547 | — | 6266.882 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 803.052 | 826.363 | 958.648 | — | 2443.074 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 778.966 | 787.577 | 927.307 | — | 2452.985 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
