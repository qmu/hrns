# hrns desktop text v4 · background · offline · vm · 2026-12-23T15:20:46.153121+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 932.172 | 1059.932 | 1479.728 | — | 3778.267 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 703.651 | 813.086 | 1211.406 | — | 3585.137 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 734.945 | 750.747 | 934.412 | — | 6213.186 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1029.214 | 1042.849 | 1186.037 | — | 6224.045 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 544.003 | 647.395 | 912.568 | — | 1389.272 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 533.544 | 566.588 | 846.17 | — | 1358.977 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 523.659 | 597.573 | 830.313 | — | 3606.673 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 475.477 | 535.292 | 768.314 | — | 3501.401 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 434.585 | 446.802 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 436.225 | 448.398 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
