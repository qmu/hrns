# hrns desktop text v4 · background · offline · vm · 2026-12-23T14:06:28.593032+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 821.785 | 958.837 | 1386.356 | — | 4086.408 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 716.371 | 806.848 | 1211.827 | — | 3496.936 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 694.798 | 706.574 | 848.551 | — | 1716.022 | 1 | 0 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 846.386 | 858.185 | 1000.495 | — | 6179.81 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 476.835 | 606.943 | 873.143 | — | 1358.64 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 490.223 | 525.66 | 774.256 | — | 1259.05 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 458.635 | 497.163 | 727.737 | — | 3445.311 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 532.999 | 580.57 | 825.998 | — | 3628.118 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 461.904 | 472.759 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 425.938 | 435.577 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
