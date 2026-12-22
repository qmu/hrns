# hrns desktop text v4 · background · offline · vm · 2026-12-22T19:20:43.132253+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1297.726 | 1316.093 | 1582.502 | — | 12956.63 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 2044.356 | 2053.015 | 2234.291 | — | 13311.735 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1513.608 | 1515.972 | 1664.897 | — | 4994.091 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1398.247 | 1400.935 | 1564.303 | — | 4953.856 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 742.311 | 751.719 | 899.507 | — | 4839.682 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 664.157 | 671.311 | 824.338 | — | 5003.202 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 531.758 | 566.535 | 715.977 | — | 7672.638 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 518.819 | 550.645 | 701.358 | — | 6134.002 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 782.63 | 795.198 | 932.863 | — | 2612.783 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 754.164 | 773.705 | 913.069 | — | 2458.263 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
