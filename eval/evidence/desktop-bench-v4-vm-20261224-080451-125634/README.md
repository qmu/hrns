# hrns desktop text v4 · background · offline · vm · 2026-12-23T23:05:17.331702+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 820.683 | 1258.546 | 1411.793 | — | 12887.955 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 906.45 | 1351.459 | 1506.416 | — | 12790.764 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 696.333 | 1097.96 | 1237.803 | — | 2958.964 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 475.277 | 854.58 | 989.806 | — | 2729.772 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 822.798 | 834.119 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 751.534 | 765.208 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1488.839 | 1504.249 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1126.536 | 1142.234 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 532.504 | 828.307 | 988.09 | — | 3812.357 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 491.899 | 773.928 | 911.974 | — | 3685.452 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 525.849 | — | — | — | 537.352 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 476.456 | — | — | — | 487.466 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
