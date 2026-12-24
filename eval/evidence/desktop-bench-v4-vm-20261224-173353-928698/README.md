# hrns desktop text v4 · background · offline · vm · 2026-12-24T08:34:24.923981+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1118.451 | 1269.893 | 1771.87 | — | 4715.861 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 853.064 | 1314.056 | 1725.235 | — | 4573.245 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 782.29 | 803.11 | 968.892 | — | 1944.691 | 1 | 0 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 845.537 | 846.232 | 1029.407 | — | 6669.73 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 644.73 | 761.652 | 1028.4 | — | 1563.261 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 655.801 | 716.786 | 1000.174 | — | 1532.195 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 678.362 | 730.525 | 992.75 | — | 3999.797 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 645.626 | 735.967 | 967.262 | — | 3861.875 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 618.85 | 632.416 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 756.945 | 777.206 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
