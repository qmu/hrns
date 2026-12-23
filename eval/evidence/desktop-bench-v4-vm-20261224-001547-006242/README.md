# hrns desktop text v4 · background · offline · vm · 2026-12-23T15:16:14.660662+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1163.983 | 1179.979 | 1395.162 | — | 11991.447 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1644.713 | 1645.221 | 1816.856 | — | 11117.483 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1274.628 | 1276.98 | 1443.908 | — | 4847.481 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1212.294 | 1214.511 | 1376.496 | — | 4613.046 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 761.211 | 767.802 | 917.16 | — | 4864.723 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 738.393 | 747.137 | 893.686 | — | 4954.896 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 481.627 | 514.108 | 657.195 | — | 7236.375 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 511.927 | 545.724 | 694.788 | — | 6186.727 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 759.832 | 769.013 | 905.62 | — | 2427.478 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 771.548 | 784.179 | 930.187 | — | 2503.559 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
