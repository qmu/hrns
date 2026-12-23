# hrns desktop text v4 · background · offline · vm · 2026-12-23T13:09:06.161990+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 952.209 | 1401.097 | 1558.489 | — | 13009.827 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 1127.111 | 1568.047 | 1725.228 | — | 12442.191 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 578.381 | 943.395 | 1076.207 | — | 2788.983 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 471.811 | 853.452 | 1000.893 | — | 2727.621 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 823.134 | 835.732 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 659.041 | 670.102 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1455.091 | 1468.416 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 937.659 | 948.054 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 570.894 | 862.15 | 1164.787 | — | 3953.738 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 470.134 | 754.836 | 893.275 | — | 3598.198 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 456.08 | — | — | — | 469.913 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 440.443 | — | — | — | 451.761 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
