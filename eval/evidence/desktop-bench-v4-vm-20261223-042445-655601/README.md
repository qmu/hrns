# hrns desktop text v4 · background · offline · vm · 2026-12-22T19:25:23.118277+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1588.895 | 1745.36 | 2186.915 | — | 5862.208 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 1484.947 | 1573.187 | 2044.702 | — | 5357.192 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 1012.37 | 1057.158 | 1312.657 | — | 7178.473 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1193.243 | 1207.681 | 1362.195 | — | 8527.848 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 1197.681 | 1294.585 | 1560.176 | — | 2583.094 | 3 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 1437.29 | 1638.393 | 1938.53 | — | 2590.28 | 3 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 877.05 | 965.786 | 1222.672 | — | 5162.008 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 926.681 | 1024.231 | 1262.826 | — | 4949.275 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 907.205 | 939.013 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 957.377 | 1001.671 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
