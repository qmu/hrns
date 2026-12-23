# hrns desktop text v4 · background · live · vm · 2026-12-23T23:18:16.860664+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1582.925 | 1981.266 | 2374.086 | 9490.505 | 9538.501 | 5 | 0 | 1 | pass | True | False |
| L4-1 | ja-JP | — | 4294.587 | 7307.127 | 7697.409 | — | 23424.758 | 7 | 1 | 7 | fail | False | False |
| L4-2 | en-US | — | 1500.015 | 1810.93 | 1944.551 | 11219.145 | 11230.541 | 7 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1328.018 | 1631.271 | 1774.599 | 10624.229 | 10642.85 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 1473.56 | 1939.435 | 3108.905 | 6207.68 | 6226.03 | 4 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 1194.735 | 1660.939 | 3393.485 | 7007.089 | 7029.36 | 4 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1370.212 | 1777.546 | 2012.426 | 10003.639 | 10019.449 | 5 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 1463.949 | 1870.22 | 2096.988 | 9109.307 | 9121.542 | 5 | 0 | 0 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 3784.675 | 3803.713 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1733.812 | 1753.044 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- decision_failed
