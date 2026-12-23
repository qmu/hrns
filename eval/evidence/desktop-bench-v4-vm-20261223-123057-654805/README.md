# hrns desktop text v4 · background · offline · vm · 2026-12-23T03:31:33.513257+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 936.779 | 1379.723 | 1547.461 | — | 14388.082 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 1011.615 | 1450.319 | 1605.736 | — | 14412.621 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 614.001 | 980.394 | 1120.211 | — | 2931.685 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 539.952 | 918.502 | 1061.395 | — | 2746.939 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 859.641 | 870.674 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 726.926 | 737.824 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1426.444 | 1438.979 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1018.529 | 1029.969 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 530.447 | 819.397 | 963.026 | — | 4164.09 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 567.883 | 853.082 | 992.708 | — | 3890.478 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 552.232 | — | — | — | 565.185 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 563.513 | — | — | — | 575.584 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
