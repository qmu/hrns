# hrns desktop text v3 · background · offline · vm · 2026-12-20T01:21:16.699672+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4f9e044fd2450562b30f01b0c45822eefb0aadd7
Binary SHA-256 `0b7e1af7add09bb594a04800166963560f887c6527b9e27d368e2b7e69c5a88f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 897.628 | 898.258 | 1365.321 | — | 4360.398 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 585.012 | 594.914 | 989.718 | — | 2377.768 | 5 | 0 | 4 | fail |
| L4-2 | en-US | — | 624.947 | 635.899 | 812.341 | — | 5002.72 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 481.447 | 493.016 | 619.174 | — | 4465.22 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 999.021 | 1011.38 | 1245.693 | — | 1846.853 | 3 | 0 | 2 | pass |
| L4-3 | ja-JP | — | 497.5 | 509.136 | 750.399 | — | 1225.074 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 452.077 | 463.049 | 689.25 | — | 3377.577 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 435.088 | 446.687 | 679.635 | — | 3322.964 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 461.653 | 472.465 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 411.754 | 422.921 | 0 | 1 | 0 | pass |

- unsupported_background
