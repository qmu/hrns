# hrns desktop text v4 · background · offline · vm · 2026-12-23T22:58:23.517694+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1180.783 | 1199.744 | 1374.019 | — | 12085.906 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1537.914 | 1545.904 | 1702.763 | — | 10977.626 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1355.21 | 1357.37 | 1565.946 | — | 4910.842 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1240.827 | 1243.33 | 1425.389 | — | 4655.781 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 729.164 | 744.256 | 906.229 | — | 4899.47 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 624.956 | 631.455 | 769.488 | — | 4696.958 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 492.674 | 524.016 | 667.682 | — | 7311.4 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 496.61 | 540.807 | 694.374 | — | 6286.68 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 724.406 | 734.26 | 868.729 | — | 2386.104 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 821.491 | 831.641 | 974.458 | — | 2523.382 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
