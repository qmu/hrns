# hrns desktop text v4 · background · offline · vm · 2026-12-23T23:59:35.436971+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1378.313 | 1400.172 | 1795.785 | — | 11811.672 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1106.362 | 1114.542 | 1277.252 | — | 12474.029 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1234.882 | 1240.723 | 1443.329 | — | 4781.075 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1163.948 | 1166.146 | 1317.32 | — | 4542.259 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 699.872 | 706.805 | 845.459 | — | 4786.37 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 662.84 | 663.438 | 795.959 | — | 4709.022 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 542.755 | 578.47 | 718.931 | — | 7235.668 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 522.675 | 554.666 | 697.583 | — | 6283.692 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 813.225 | 821.63 | 975.761 | — | 2574.347 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 915.902 | 925.458 | 1094.844 | — | 2754.925 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
