# hrns desktop text v4 · background · offline · vm · 2026-12-23T14:01:57.618273+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1028.539 | 1043.655 | 1202.49 | — | 11759.948 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1598.93 | 1605.54 | 1780.309 | — | 11596.574 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1412.256 | 1414.549 | 1570.705 | — | 4872.536 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1214.838 | 1216.964 | 1385.648 | — | 4567.483 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 716.753 | 717.36 | 875.653 | — | 4841.111 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 649.15 | 662.558 | 796.189 | — | 4783.555 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 496.825 | 540.019 | 685.072 | — | 7160.234 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 476.129 | 515.238 | 660.898 | — | 6172.521 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 812.293 | 821.098 | 959.083 | — | 2441.426 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 738.911 | 747.756 | 879.855 | — | 2444.418 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
