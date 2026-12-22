# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:38:46.008284+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9f075eda685acb6a3706ddca5d8955e738f6a22e
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1251.448 | 1731.077 | 1896.886 | — | 14695.795 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 622.828 | 1061.821 | 1213.54 | — | 12942.409 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 872.74 | 1269.013 | 1466.809 | — | 4165.196 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 647.353 | 1025.746 | 1168.148 | — | 3038.689 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 887.484 | 906.165 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 922.97 | 936.893 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1537.144 | 1554.95 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1069.111 | 1082.203 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 863.402 | 1154.094 | 1298.196 | — | 4377.788 | 4 | 0 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 598.302 | 881.417 | 1024.531 | — | 4153.486 | 4 | 0 | 3 | pass | True | False |
| L3-6 | en-US | — | 649.643 | — | — | — | 666.699 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 645.288 | — | — | — | 664.031 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
