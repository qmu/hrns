# hrns desktop text v4 · background · live · vm · 2026-12-23T13:10:59.817960+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 22714.722 | 23124.885 | 23291.074 | — | 41061.807 | 9 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | 23160.791 | 23584.122 | 23742.851 | — | 56156.889 | 9 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 20360.898 | 20645.699 | 20806.224 | — | 32899.677 | 8 | 1 | 4 | pass | True | False |
| L5-2 | ja-JP | — | 18497.367 | 18784.509 | 18929.791 | — | 30677.038 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 9904.884 | 10359.679 | 10488.791 | — | 39028.206 | 4 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 15445.195 | 15895.718 | 16045.699 | — | 48283.809 | 4 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 2404.952 | 3623.338 | 3754.171 | — | 25445.565 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | 2969.061 | 4865.817 | 5010.892 | — | 25962.353 | 2 | 2 | 2 | fail | False | False |
| L5-5 | en-US | — | 14213.082 | 14540.441 | 14690.568 | — | 29541.843 | 7 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 14764.282 | 15097.434 | 15243.445 | — | 34291.079 | 6 | 1 | 1 | fail | False | False |

State success 5/10 measured. Verifier rejected 0/5 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- mail_body_mismatched

- step_limit
