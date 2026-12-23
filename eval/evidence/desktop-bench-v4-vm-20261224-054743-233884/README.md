# hrns desktop text v4 · background · offline · vm · 2026-12-23T20:48:12.180762+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1189.974 | 1203.906 | 1422.617 | — | 11879.414 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1126.263 | 1134.024 | 1290.654 | — | 11334.213 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1424.536 | 1426.781 | 1572.92 | — | 4836.532 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1315.849 | 1322.475 | 1482.928 | — | 4663.595 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 716.847 | 717.469 | 855.981 | — | 4844.463 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 598.429 | 604.738 | 748.557 | — | 4657.649 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 489.822 | 523.231 | 662.118 | — | 7306.713 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 519.929 | 556.731 | 721.628 | — | 6199.906 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 791.124 | 799.769 | 939.598 | — | 2465.986 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 762.131 | 777.813 | 909.967 | — | 2470.078 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
