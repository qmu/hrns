# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:37:21.662308+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9f075eda685acb6a3706ddca5d8955e738f6a22e
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 874.43 | 1000.462 | — | — | 1645.284 | 1 | 0 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 609.065 | 625.259 | 1052.941 | — | 3885.787 | 6 | 0 | 6 | pass | True | False |
| L4-2 | en-US | — | 888.458 | 889.087 | 1038.847 | — | 6440.578 | 5 | 0 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 675.208 | 693.693 | 873.642 | — | 6079.459 | 5 | 0 | 4 | pass | True | False |
| L4-3 | en-US | — | 1121.253 | 1134.508 | 1386.293 | — | 2073.685 | 2 | 0 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 853.83 | 864.992 | 1129.374 | — | 1626.602 | 2 | 0 | 1 | pass | True | False |
| L4-4 | en-US | — | 443.293 | 452.623 | 682.985 | — | 3395.085 | 5 | 0 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 590.217 | 602.673 | 846.843 | — | 3827.005 | 5 | 0 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 726.814 | 756.522 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 609.995 | 626.096 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
