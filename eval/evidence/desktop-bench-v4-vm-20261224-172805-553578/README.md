# hrns desktop text v4 · background · offline · vm · 2026-12-24T08:28:34.427602+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1075.325 | 1090.248 | 1393.912 | — | 13626.245 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 960.712 | 973.345 | 1156.409 | — | 11020.279 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1426.401 | 1429.033 | 1598.253 | — | 5163.448 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1687.268 | 1687.884 | 1848.362 | — | 5385.824 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 681.643 | 689.563 | 824.677 | — | 4748.02 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 650.966 | 659.129 | 800.748 | — | 4734.437 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 510.378 | 543.762 | 693.726 | — | 7506.141 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 552.524 | 614.732 | 764.063 | — | 6911.196 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 880.247 | 888.69 | 1026.2 | — | 2635.217 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 785.649 | 792.37 | 935.281 | — | 2528.607 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
