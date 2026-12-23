# hrns desktop text v4 · background · offline · vm · 2026-12-23T05:01:34.787397+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 938.085 | 1402.003 | 1604.354 | — | 13603.34 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 779.579 | 1221.777 | 1379.454 | — | 13372.085 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 650.619 | 1014.89 | 1163.772 | — | 2953.51 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 562.685 | 944.548 | 1086.7 | — | 2950.335 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 925.998 | 936.742 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 861.546 | 873.807 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1522.329 | 1542.605 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1078.613 | 1090.624 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 1036.71 | 1326.47 | 1474.693 | — | 4404.554 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 503.354 | 786.63 | 928.26 | — | 3739.372 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 515.425 | — | — | — | 527.27 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 503.362 | — | — | — | 515.928 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
