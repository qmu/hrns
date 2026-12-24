# hrns desktop text v4 · background · live · vm · 2026-12-24T08:40:02.966108+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 4530.607 | 4941.668 | 5146.553 | 17892.991 | 17919.297 | 4 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 28068.024 | 28491.613 | 28655.775 | 42580.739 | 42610.456 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 24017.334 | 24306.183 | 24467.108 | — | 36145.544 | 6 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | — | — | — | — | 3941.737 | 1 | 0 | 1 | fail | False | False |
| L5-3 | en-US | — | 2338.769 | 2787.619 | 2922.164 | 12031.414 | 12085.556 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 3602.938 | 4050.213 | 4189.813 | 24084.998 | 24107.04 | 8 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 2474.582 | 4109.195 | 4324.827 | 26079.098 | 26093.82 | 17 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 1646.746 | 3482.801 | 3711.078 | 24949.924 | 24964.97 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 2947.177 | 3274.888 | 3415.282 | — | 5348.177 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3161.16 | 3493.984 | 3638.296 | — | 5623.319 | 2 | 0 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- mode_escalation_required
