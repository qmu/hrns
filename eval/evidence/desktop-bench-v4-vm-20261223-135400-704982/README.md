# hrns desktop text v4 · background · offline · vm · 2026-12-23T04:54:29.108210+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1028.267 | 1041.516 | 1237.434 | — | 11743.381 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1306.708 | 1307.205 | 1493.208 | — | 11268.487 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1321.492 | 1323.991 | 1482.335 | — | 4747.731 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1316.526 | 1319.0 | 1499.602 | — | 4717.891 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 732.855 | 733.361 | 872.026 | — | 4788.65 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 707.712 | 713.342 | 844.607 | — | 4773.288 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 476.007 | 507.713 | 659.04 | — | 7262.415 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 513.722 | 543.001 | 684.116 | — | 6070.255 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 815.452 | 823.375 | 956.605 | — | 2471.087 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 836.841 | 848.799 | 983.279 | — | 2516.519 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
