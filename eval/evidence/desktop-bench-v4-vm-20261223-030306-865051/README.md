# hrns desktop text v4 · background · live · vm · 2026-12-22T18:03:44.308237+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 999310d927f1d8c4b687d42f88ca72c79fb6e6a2
Binary SHA-256 `d16fadcc8235f21a8dc104dc4ba77cde8aefec8646cc9037c522a7c89ef1bbf7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3444.486 | 3842.428 | 4243.198 | — | 17530.703 | 4 | 0 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 2284.121 | 2682.969 | 3075.675 | — | 16866.945 | 6 | 0 | 7 | pass | True | False |
| L4-2 | en-US | — | 2985.804 | 3295.299 | 3430.105 | — | 13144.23 | 4 | 0 | 3 | pass | True | False |
| L4-2 | ja-JP | — | 2049.187 | 2351.424 | 2491.049 | — | 10411.678 | 4 | 0 | 3 | pass | True | False |
| L4-3 | en-US | — | 1879.593 | 2350.123 | 2603.998 | — | 5535.684 | 2 | 0 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 2228.633 | 2695.007 | 2947.943 | — | 5908.799 | 2 | 0 | 1 | pass | True | False |
| L4-4 | en-US | — | 1799.479 | 2223.368 | 2449.03 | — | 9371.533 | 3 | 0 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 2246.025 | 2670.337 | 2900.065 | — | 9049.932 | 3 | 0 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2854.515 | 2881.593 | 0 | 1 | 0 | fail | False | False |
| L4-5 | ja-JP | — | — | — | — | 2855.132 | 2881.87 | 0 | 1 | 0 | pass | True | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- decision_unavailable

- native state or operation mismatch
