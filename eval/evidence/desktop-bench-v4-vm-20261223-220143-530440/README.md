# hrns desktop text v4 · background · offline · vm · 2026-12-23T13:02:12.215207+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1037.89 | 1038.461 | 1207.062 | — | 11674.697 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1626.343 | 1633.209 | 1810.208 | — | 11522.688 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1352.091 | 1352.658 | 1550.088 | — | 4804.398 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1262.986 | 1265.41 | 1421.565 | — | 4725.717 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 734.102 | 744.511 | 883.104 | — | 4868.473 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 597.335 | 603.743 | 738.2 | — | 4717.019 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 499.382 | 533.219 | 680.436 | — | 7133.857 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 476.624 | 512.056 | 653.181 | — | 6205.906 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 817.034 | 836.685 | 972.7 | — | 2504.3 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 793.808 | 794.41 | 932.791 | — | 2490.212 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
