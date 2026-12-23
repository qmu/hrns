# hrns desktop text v4 · background · live · vm · 2026-12-23T05:03:47.946654+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 26995.92 | 27421.454 | 27613.608 | — | 42833.872 | 6 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 26880.977 | 27168.42 | 27312.478 | — | 43042.063 | 6 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 24319.08 | 24605.02 | 24748.36 | — | 46952.924 | 9 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 10894.781 | 11345.169 | 11483.504 | — | 37947.785 | 5 | 1 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 8831.375 | 9282.365 | 9417.831 | — | 50166.278 | 7 | 1 | 1 | fail | True | True |
| L5-4 | en-US | — | 6793.491 | — | — | — | 15240.287 | 1 | 1 | 1 | fail | False | False |
| L5-4 | ja-JP | — | 2504.125 | 5505.23 | 5648.34 | — | 13617.653 | 2 | 2 | 2 | fail | False | False |
| L5-5 | en-US | — | 24537.797 | 24991.715 | 25136.387 | — | 57219.968 | 7 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 15346.906 | 15676.988 | 15816.118 | — | 37000.618 | 6 | 1 | 1 | fail | False | False |

State success 4/9 measured. Verifier rejected 2/4 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- mail_body_mismatched

- unsupported_background
