# hrns desktop text v4 · background · live · vm · 2026-12-23T09:41:42.257623+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3195.729 | 7160.416 | 7552.848 | — | 28583.3 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2843.124 | 6704.847 | 7093.153 | — | 30048.802 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 4151.572 | 4461.184 | 4601.527 | — | 36160.957 | 5 | 2 | 3 | pass | True | False |
| L4-2 | ja-JP | — | 6754.585 | 7057.556 | 7204.219 | — | 27752.578 | 5 | 2 | 3 | pass | True | False |
| L4-3 | en-US | — | 2396.888 | 4622.452 | 4883.128 | — | 25112.206 | 3 | 1 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 1552.853 | 3362.268 | 7178.541 | — | 60950.788 | 7 | 2 | 3 | pass | True | False |
| L4-4 | en-US | — | 3109.81 | 4834.206 | 5065.007 | — | 42235.127 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 4436.552 | 8156.068 | 8391.004 | — | 25602.992 | 3 | 2 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2036.213 | 2057.742 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3427.081 | 3449.533 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
