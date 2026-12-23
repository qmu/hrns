# hrns desktop text v4 · background · live · vm · 2026-12-23T14:30:49.235760+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3746.752 | 7045.999 | 7455.913 | — | 29594.389 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 3324.602 | 5803.028 | 6210.246 | — | 35436.167 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 3392.015 | 3702.584 | 3835.379 | — | 4720.257 | 1 | 0 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 4003.512 | 4308.311 | 4441.233 | — | 37959.041 | 4 | 2 | 2 | pass | True | False |
| L4-3 | en-US | — | 2131.531 | 4066.255 | 4336.593 | — | 43815.142 | 3 | 1 | 1 | fail | True | False |
| L4-3 | ja-JP | — | 2076.071 | 3647.746 | 3918.853 | — | 44769.485 | 4 | 1 | 2 | fail | True | False |
| L4-4 | en-US | — | 3567.461 | 8424.844 | 8667.033 | — | 19121.596 | 3 | 2 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 3450.361 | 5280.806 | 5524.827 | — | 10608.411 | 2 | 1 | 0 | fail | False | False |
| L4-5 | en-US | — | — | — | — | 1598.982 | 1620.91 | 0 | 1 | 0 | fail | False | False |
| L4-5 | ja-JP | — | — | — | — | 1461.302 | 1480.052 | 0 | 1 | 0 | pass | True | False |

State success 7/10 measured. Verifier rejected 0/7 state successes.

- confirmation_required

- decision_failed

- native state or operation mismatch

- unsupported_background
