# hrns desktop text v4 · background · live · vm · 2026-12-23T15:24:51.614900+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 18011.021 | 18423.921 | 18589.121 | — | 41353.284 | 9 | 0 | 3 | fail | False | False |
| L5-1 | ja-JP | — | — | — | — | — | 33040.94 | 6 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 19843.066 | 20130.78 | 20296.625 | — | 44220.411 | 10 | 1 | 4 | pass | True | False |
| L5-2 | ja-JP | — | — | — | — | — | 5590.527 | 2 | 0 | 2 | fail | False | False |
| L5-3 | en-US | — | 11022.981 | 11471.644 | 11607.296 | — | 52495.043 | 6 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 12513.613 | 12965.848 | 13101.179 | — | 39909.655 | 6 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 2963.193 | 5209.466 | 5352.86 | — | 44283.861 | 5 | 5 | 5 | fail | False | False |
| L5-4 | ja-JP | — | 4300.446 | 6474.259 | 6620.135 | — | 25219.177 | 2 | 2 | 2 | fail | False | False |
| L5-5 | en-US | — | 11212.723 | 11543.032 | 11685.475 | — | 23817.374 | 5 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 10656.918 | 10987.306 | 11153.889 | — | 31812.371 | 6 | 1 | 1 | fail | False | False |

State success 3/10 measured. Verifier rejected 0/3 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- mail_body_mismatched
