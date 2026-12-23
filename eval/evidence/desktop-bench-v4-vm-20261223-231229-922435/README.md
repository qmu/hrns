# hrns desktop text v4 · background · live · vm · 2026-12-23T14:12:56.380516+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 18179.741 | 18589.911 | 18758.456 | — | 58001.641 | 9 | 1 | 2 | pass | True | False |
| L5-1 | ja-JP | — | 41081.71 | 41506.076 | 41664.209 | — | 72746.97 | 9 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 14355.954 | 14642.5 | 14809.263 | — | 22978.329 | 6 | 1 | 3 | pass | True | False |
| L5-2 | ja-JP | — | 24153.239 | 24439.417 | 24594.815 | — | 36108.736 | 9 | 1 | 3 | pass | True | False |
| L5-3 | en-US | — | 6398.375 | 6849.078 | 7005.415 | — | 26942.114 | 5 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 7156.569 | 7606.432 | 7762.039 | — | 37476.988 | 6 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 2536.97 | 4387.559 | 4542.649 | — | 85225.044 | 8 | 7 | 6 | fail | False | False |
| L5-4 | ja-JP | — | 3454.247 | 5371.027 | 5510.929 | — | 71096.576 | 9 | 9 | 9 | fail | True | False |
| L5-5 | en-US | — | 19445.974 | 19777.918 | 19938.277 | — | 33321.213 | 5 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 26274.335 | 26601.788 | 26761.422 | — | 38829.108 | 9 | 1 | 1 | fail | False | False |

State success 6/10 measured. Verifier rejected 0/6 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- mail_body_mismatched

- unsupported_background
