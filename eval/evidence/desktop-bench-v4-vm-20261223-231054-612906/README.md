# hrns desktop text v4 · background · offline · vm · 2026-12-23T14:11:23.426448+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 883.636 | 1323.226 | 1472.096 | — | 12644.531 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 927.479 | 1366.192 | 1510.076 | — | 12505.408 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 748.12 | 1112.934 | 1250.588 | — | 2980.072 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 502.694 | 882.796 | 1038.837 | — | 2747.566 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 758.169 | 769.12 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 718.21 | 729.138 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1280.592 | 1297.234 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1001.296 | 1012.614 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 522.818 | 811.9 | 970.73 | — | 3742.387 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 473.293 | 754.457 | 890.517 | — | 3598.662 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 506.569 | — | — | — | 517.554 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 459.715 | — | — | — | 471.014 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
