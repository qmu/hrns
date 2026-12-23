# hrns desktop text v4 · background · live · vm · 2026-12-23T04:09:09.796053+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 5188.796 | 9688.879 | 10079.003 | — | 30347.944 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2502.265 | 7475.835 | 7867.827 | — | 35760.462 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 9963.476 | 10274.78 | 10410.831 | — | 30244.044 | 4 | 2 | 4 | fail | False | False |
| L4-2 | ja-JP | — | 13314.756 | 13623.902 | 13761.296 | — | 55516.882 | 9 | 4 | 7 | fail | False | False |
| L4-3 | en-US | — | 2489.562 | 4423.781 | 4676.673 | — | 8547.734 | 2 | 1 | 2 | fail | True | True |
| L4-3 | ja-JP | — | 4307.783 | 6266.817 | 6520.749 | — | 11141.713 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 3366.631 | 7446.757 | 7671.862 | — | 22571.545 | 3 | 2 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 2858.48 | 5921.072 | 6149.914 | — | 31341.67 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | — | 1514.757 | 0 | 1 | 0 | fail | False | False |
| L4-5 | ja-JP | — | — | — | — | 1649.477 | 1660.48 | 0 | 1 | 0 | pass | True | False |

State success 7/10 measured. Verifier rejected 1/7 state successes.

- completion_unconfirmed

- confirmation_required

- invalid_actor_command

- stopped_before_results
