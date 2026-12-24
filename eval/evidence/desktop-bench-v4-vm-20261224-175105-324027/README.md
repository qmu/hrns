# hrns desktop text v4 · background · live · vm · 2026-12-24T08:51:38.038630+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2174.996 | 2572.064 | 2967.353 | 8692.168 | 8711.455 | 5 | 0 | 1 | pass | True | False |
| L4-1 | ja-JP | — | 4487.407 | 7292.893 | 7689.125 | — | 29204.894 | 7 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 1839.639 | 2159.274 | 2292.407 | 10669.2 | 10692.058 | 7 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1406.259 | 1710.636 | 1852.283 | 9849.575 | 9905.889 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 2012.986 | 2478.247 | 5323.458 | 8108.023 | 8121.524 | 5 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 1214.397 | 1677.511 | 3056.766 | 6312.622 | 6327.806 | 4 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1818.178 | 2224.92 | 2452.977 | 10002.679 | 10017.611 | 5 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 1839.622 | 2245.648 | 2473.34 | 9401.108 | 9413.491 | 5 | 0 | 0 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 3509.185 | 3526.315 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3430.563 | 3446.199 | 0 | 2 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
