# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:51:08.072024+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ebe485a0496da6c72191fc8a0e905acd74bb2bdb
Binary SHA-256 `ae605d36520acaece64a84ae7a965514682bb077dca8c560aca4e354d6a42a77`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1124.173 | 1137.216 | 1307.617 | — | 12275.954 | 15 | 1 | 1 | fail | True | True |
| L5-1 | ja-JP | — | 1613.278 | 1626.239 | 1804.483 | — | 12379.655 | 15 | 1 | 1 | fail | True | True |
| L5-2 | en-US | — | 2266.034 | 2268.811 | 2429.713 | — | 6240.744 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1589.765 | 1592.304 | 1947.041 | — | 5808.188 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 1462.729 | 1477.406 | 1668.892 | — | 7426.895 | 7 | 0 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 759.274 | 767.363 | 921.086 | — | 4768.061 | 7 | 0 | 1 | pass | True | False |
| L5-4 | en-US | — | 637.566 | 659.624 | 823.329 | — | 7991.551 | 9 | 0 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 570.635 | 585.032 | 732.801 | — | 7332.588 | 8 | 0 | 7 | pass | True | False |
| L5-5 | en-US | — | 932.939 | 942.984 | 1080.208 | — | 2851.23 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 944.194 | 952.279 | 1101.21 | — | 2952.203 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 2/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed
