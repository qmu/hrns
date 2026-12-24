# hrns desktop text v4 · background · offline · vm · 2026-12-24T00:06:42.108620+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 721.069 | 1165.253 | 1321.458 | — | 12890.234 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 1072.434 | 1527.357 | 1678.597 | — | 12477.534 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 676.801 | 1075.643 | 1218.02 | — | 3075.611 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 483.984 | 861.176 | 1008.921 | — | 2733.452 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 896.665 | 909.183 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 765.682 | 777.418 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1639.371 | 1660.988 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 967.665 | 980.636 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 507.683 | 799.235 | 942.603 | — | 3738.499 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 486.563 | 767.797 | 908.323 | — | 3664.6 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 497.902 | — | — | — | 509.488 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 537.474 | — | — | — | 550.493 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
