# hrns desktop text v4 · background · offline · vm · 2026-12-23T21:58:42.262314+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1096.509 | 1533.713 | 1696.386 | — | 13118.444 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 675.687 | 1114.319 | 1267.411 | — | 12789.92 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 607.032 | 972.344 | 1116.506 | — | 2842.586 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 489.772 | 869.078 | 1004.113 | — | 2677.399 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 882.479 | 897.257 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 712.354 | 725.401 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1529.615 | 1549.818 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1117.063 | 1129.132 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 627.159 | 916.779 | 1057.904 | — | 3851.996 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 483.699 | 764.764 | 904.785 | — | 3659.391 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 540.216 | — | — | — | 552.171 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 451.794 | — | — | — | 463.892 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
