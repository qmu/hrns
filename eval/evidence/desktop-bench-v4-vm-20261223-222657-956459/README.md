# hrns desktop text v4 · background · live · vm · 2026-12-23T13:27:30.061573+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1971.218 | 5231.413 | 5621.246 | — | 23114.444 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2202.727 | 4693.831 | 5094.601 | — | 41243.648 | 7 | 2 | 9 | pass | True | False |
| L4-2 | en-US | — | 2831.371 | 3140.854 | 3279.117 | — | 25256.487 | 4 | 2 | 2 | pass | True | False |
| L4-2 | ja-JP | — | 6199.984 | 6506.222 | 6649.151 | — | 33316.553 | 4 | 2 | 3 | pass | True | False |
| L4-3 | en-US | — | 2256.759 | 3658.611 | 3927.867 | — | 40897.379 | 5 | 1 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 3510.821 | — | — | — | 3522.924 | 1 | 0 | 1 | fail | False | False |
| L4-4 | en-US | — | 4632.181 | 8632.821 | 8872.508 | — | 26899.385 | 5 | 2 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 1946.793 | 4665.495 | 4911.148 | — | 22620.175 | 4 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 3270.437 | 3281.594 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 2703.065 | 2725.682 | 0 | 2 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- confirmation_required
