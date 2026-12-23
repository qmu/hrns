# hrns desktop text v4 · background · offline · vm · 2026-12-23T20:52:35.062283+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3590.643 | 3721.772 | 4214.095 | — | 6739.024 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 588.724 | 666.64 | 1068.173 | — | 3456.88 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 785.527 | 801.884 | 952.41 | — | 6133.49 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 993.638 | 1003.313 | 1155.862 | — | 6182.532 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 547.724 | 620.817 | 878.302 | — | 1368.888 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 490.529 | 551.111 | 798.507 | — | 1283.452 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 509.075 | 610.399 | 839.889 | — | 3586.618 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 506.801 | 577.048 | 807.641 | — | 3629.516 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 523.484 | 534.414 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 451.496 | 462.502 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
