# hrns desktop text v4 · background · live · vm · 2026-12-23T05:21:20.116858+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2134.11 | — | — | — | 11903.546 | 1 | 1 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 3368.852 | 8268.171 | 8658.144 | — | 35241.322 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 3452.514 | 3764.382 | 3898.339 | — | 26126.57 | 4 | 2 | 2 | pass | True | False |
| L4-2 | ja-JP | — | 3856.966 | 4161.287 | 4294.738 | — | 31233.26 | 6 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 1787.607 | 3970.987 | 4226.087 | — | 7309.546 | 2 | 1 | 2 | fail | True | True |
| L4-3 | ja-JP | — | 1837.467 | 3894.109 | 4153.722 | — | 9629.681 | 2 | 1 | 2 | fail | True | True |
| L4-4 | en-US | — | 1776.548 | 5102.269 | 5332.814 | — | 32383.225 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 2137.331 | 6045.127 | 6275.862 | — | 18221.175 | 3 | 2 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 1711.211 | 1756.168 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3015.178 | 3034.21 | 0 | 2 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 2/9 state successes.

- completion_unconfirmed

- confirmation_required
