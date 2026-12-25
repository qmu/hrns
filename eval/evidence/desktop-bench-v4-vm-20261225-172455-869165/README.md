# hrns desktop text v4 · background · live · vm · 2026-12-25T08:25:50.702392+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a505d9a09312e71992700290d88176f60fa03670
Binary SHA-256 `7fb23821360aeba152ce678c48b321a0cdb50a469ea7f6408470cb5153fbf9e2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 4856.718 | — | 6119.336 | — | 24452.643 | 4 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 4605.871 | 5030.017 | 5325.012 | — | 22842.669 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 22860.443 | 23660.163 | 24022.771 | — | 35553.87 | 7 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 29125.722 | 29722.86 | 30263.823 | — | 44453.383 | 7 | 1 | 3 | pass | True | False |
| L5-3 | en-US | — | 4781.967 | 5229.985 | 5383.77 | — | 18577.98 | 5 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 4527.339 | 4985.175 | 5162.084 | — | 16631.627 | 4 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 3795.125 | 6577.253 | 6945.509 | — | 36209.72 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 3210.437 | 5417.32 | 5728.347 | — | 16034.35 | 8 | 1 | 0 | fail | False | False |
| L5-5 | en-US | — | 5787.86 | 6188.556 | 6543.1 | — | 11956.807 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 5629.383 | 6010.137 | 6317.332 | — | 12813.578 | 3 | 0 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required
