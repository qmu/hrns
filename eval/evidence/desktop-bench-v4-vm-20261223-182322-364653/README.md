# hrns desktop text v4 · background · offline · vm · 2026-12-23T09:23:50.988101+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1282.797 | 1721.312 | 1876.587 | — | 13414.258 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 896.519 | 1389.627 | 1546.784 | — | 12746.327 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 652.984 | 1018.114 | 1169.346 | — | 2929.392 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 492.462 | 878.066 | 1029.624 | — | 2772.534 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 801.414 | 812.72 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 787.838 | 799.692 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1528.851 | 1544.616 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1068.564 | 1079.298 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 630.45 | 920.671 | 1085.759 | — | 4062.978 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 512.097 | 794.407 | 936.681 | — | 3671.385 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 491.726 | — | — | — | 505.54 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 509.424 | — | — | — | 521.615 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
