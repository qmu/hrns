# hrns desktop text v4 · background · live · vm · 2026-12-26T07:01:51.837065+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `746a01b65da414f3232663d04accb551d8d4e4c38d13329331fb277f87b60435`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3472.49 | 3882.669 | 4044.372 | 16450.756 | 16497.793 | 4 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 2558.805 | 2981.371 | 3141.298 | 16370.603 | 16407.05 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 2721.702 | 3008.247 | 3157.391 | 10355.783 | 10406.445 | 4 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 2467.66 | 2752.346 | 2906.746 | 9444.216 | 9478.855 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 3022.403 | 3470.374 | 3602.541 | 12008.185 | 12066.511 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 2347.247 | 2798.13 | 2938.254 | 15776.934 | 15795.417 | 6 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1861.736 | 3712.459 | 3917.971 | 25509.615 | 25522.072 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 1428.277 | 3716.157 | 3937.905 | 23961.627 | 23976.746 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 2064.94 | 2391.98 | 2530.451 | — | 4539.714 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3492.079 | 3818.931 | 3958.471 | — | 6014.388 | 2 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
