# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:53:53.901875+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ebe485a0496da6c72191fc8a0e905acd74bb2bdb
Binary SHA-256 `ae605d36520acaece64a84ae7a965514682bb077dca8c560aca4e354d6a42a77`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 4023.596 | 4229.363 | 4929.151 | — | 9072.118 | 6 | 0 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 1069.591 | 1070.869 | 1550.842 | — | 4677.105 | 6 | 0 | 6 | pass | True | False |
| L4-2 | en-US | — | 1417.142 | 1463.01 | 1736.657 | — | 8574.985 | 5 | 0 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 2167.257 | 2188.703 | 2412.07 | — | 9190.15 | 5 | 0 | 4 | pass | True | False |
| L4-3 | en-US | — | 2627.828 | 2648.178 | 3091.111 | — | 4047.68 | 3 | 0 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 1337.164 | 1368.613 | 1706.692 | — | 2554.297 | 2 | 0 | 1 | pass | True | False |
| L4-4 | en-US | — | 1933.836 | 1951.718 | 2253.959 | — | 6150.06 | 5 | 0 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 1781.3 | 1799.316 | 2087.143 | — | 5981.869 | 5 | 0 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 1328.618 | 1362.439 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1191.657 | 1235.296 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
