# hrns desktop text v4 · background · offline · vm · 2026-12-23T11:24:51.286977+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f7e9c08e21b4e6694824173a0b12705750ce78a
Binary SHA-256 `ea54e27d9076b6632f9c58d01f48b65ed864349f0f114054913674ab20840717`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1294.466 | 1308.826 | 1506.748 | — | 13129.165 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1013.227 | 1026.313 | 1230.476 | — | 11748.539 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1500.001 | 1507.129 | 1685.105 | — | 5231.809 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1354.871 | 1357.731 | 1520.445 | — | 4863.628 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 813.614 | 821.101 | 951.779 | — | 4849.285 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 633.046 | 638.944 | 780.023 | — | 4489.018 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 680.195 | 722.131 | 869.094 | — | 7521.415 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 520.867 | 546.816 | 698.539 | — | 6604.312 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 760.124 | 768.485 | 905.371 | — | 2454.893 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 838.715 | 848.011 | 1036.283 | — | 2660.607 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
