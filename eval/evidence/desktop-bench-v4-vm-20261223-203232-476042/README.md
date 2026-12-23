# hrns desktop text v4 · background · offline · vm · 2026-12-23T11:33:03.487154+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f7e9c08e21b4e6694824173a0b12705750ce78a
Binary SHA-256 `ea54e27d9076b6632f9c58d01f48b65ed864349f0f114054913674ab20840717`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 691.576 | 1133.204 | 1288.576 | — | 14385.485 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 846.898 | 1295.927 | 1460.789 | — | 15754.646 | 8 | 0 | 8 | fail | False | False |
| L3-2 | en-US | — | 1582.452 | 1987.083 | 2134.52 | — | 4233.973 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 709.883 | 1112.842 | 1344.406 | — | 3140.329 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 890.282 | 903.514 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 890.992 | 901.224 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1566.355 | 1586.204 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1070.76 | 1084.071 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 690.294 | 978.967 | 1227.463 | — | 4140.116 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 464.908 | 752.768 | 894.119 | — | 3727.748 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 1665.219 | — | — | — | 1705.16 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 556.617 | — | — | — | 576.391 | 1 | 0 | 1 | pass | — | False |

State success 7/10 measured. Verifier rejected 0/7 state successes.

- unsupported_background
