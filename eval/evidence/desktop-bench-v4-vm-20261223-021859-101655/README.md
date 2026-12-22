# hrns desktop text v4 · background · live · vm · 2026-12-22T17:19:37.698760+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 2271ed7c6b91218ec76ae4cbc38094ac75c5ba44
Binary SHA-256 `30f4c622d7916738afe4239f41b5971b626b13d46dfc7bf2d723525c27e5cb5d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 9628.492 | 10037.895 | 10236.645 | — | 29737.002 | 9 | 0 | 2 | pass | True | False |
| L5-1 | ja-JP | — | 10990.896 | 11416.874 | 11593.246 | — | 29428.703 | 9 | 0 | 2 | pass | True | False |
| L5-2 | en-US | — | 6953.972 | 7240.3 | 7380.401 | — | 11822.777 | 5 | 0 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 7971.521 | 8261.173 | 8406.022 | — | 13079.537 | 5 | 0 | 2 | pass | True | False |
| L5-3 | en-US | — | 3571.073 | 4018.833 | 4148.682 | — | 11508.33 | 4 | 0 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 3313.374 | 3761.765 | 3891.802 | — | 11287.476 | 4 | 0 | 1 | fail | True | True |
| L5-4 | en-US | — | 1669.575 | 1954.829 | 2108.804 | — | 21506.853 | 10 | 0 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 2468.906 | 2756.956 | 2901.494 | — | 22403.545 | 9 | 0 | 8 | pass | True | False |
| L5-5 | en-US | — | 6869.962 | 7200.377 | 7334.072 | — | 13299.723 | 6 | 0 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 5863.225 | 6193.901 | 6336.37 | — | 14917.96 | 6 | 0 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 2/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed
