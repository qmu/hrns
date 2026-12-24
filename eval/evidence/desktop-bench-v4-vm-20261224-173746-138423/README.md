# hrns desktop text v4 · background · offline · vm · 2026-12-24T08:38:13.438450+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 802.106 | 1242.77 | 1401.172 | — | 14176.516 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 606.511 | 1045.326 | 1213.175 | — | 12105.662 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 666.671 | 1064.014 | 1215.198 | — | 3033.247 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 462.39 | 840.359 | 988.255 | — | 2729.767 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 919.92 | 931.958 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 799.668 | 812.601 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1597.122 | 1613.817 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 995.561 | 1006.474 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 671.899 | 1017.917 | 1179.63 | — | 4271.772 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 503.755 | 785.14 | 925.964 | — | 3729.565 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 478.066 | — | — | — | 489.137 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 479.448 | — | — | — | 491.013 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
