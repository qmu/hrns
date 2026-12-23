# hrns desktop text v4 · background · live · vm · 2026-12-23T22:00:19.741934+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 4123.789 | 4532.556 | 4698.191 | 20421.745 | 20473.719 | 5 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 3119.086 | 3542.838 | 3715.634 | 17446.417 | 17473.219 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 20590.681 | 20877.201 | 21023.311 | — | 35344.779 | 8 | 1 | 3 | fail | True | True |
| L5-2 | ja-JP | — | 16415.661 | 16701.073 | 16845.774 | — | 25220.319 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 2792.553 | 3243.761 | 3372.213 | 12830.627 | 12903.738 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 4412.314 | 4862.444 | 4992.898 | 15316.579 | 15351.208 | 4 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1773.721 | 3970.688 | 4193.166 | 38749.656 | 38767.125 | 20 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2460.313 | 4474.262 | 4737.117 | 33949.514 | 33970.001 | 17 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 2551.209 | 2879.084 | 3022.044 | — | 4891.982 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3160.3 | 3487.652 | 3644.609 | — | 5513.275 | 2 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 1/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed
