# hrns desktop text v4 · background · offline · vm · 2026-12-24T10:22:10.210196+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 756.003 | 1199.922 | 1359.979 | — | 13492.752 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 1061.592 | 1506.59 | 1653.631 | — | 12754.787 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 804.017 | 1200.596 | 1353.707 | — | 3218.234 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 515.81 | 896.607 | 1031.784 | — | 2848.07 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 831.22 | 844.944 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 801.6 | 813.94 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1437.272 | 1453.375 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 944.318 | 955.526 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 601.303 | 892.225 | 1045.476 | — | 3951.501 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 502.192 | 784.686 | 932.309 | — | 3730.941 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 518.902 | — | — | — | 529.793 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 458.646 | — | — | — | 469.805 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
