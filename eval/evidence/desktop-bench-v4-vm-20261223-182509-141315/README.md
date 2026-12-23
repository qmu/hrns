# hrns desktop text v4 · background · live · vm · 2026-12-23T09:25:37.974564+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65126fa995489187ce94d43b27414abaad9bea1e
Binary SHA-256 `473fbc8a96c9bc10032521d859fecd4b33b1018feac1e2b4c07313be1a3ab9ed`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | 55147.543 | 6 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | — | — | — | — | 7394.401 | 2 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 12972.011 | 13257.273 | 13411.775 | — | 25466.663 | 5 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 16556.508 | 16843.99 | 17000.742 | — | 29019.779 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 7753.96 | 8206.324 | 8356.154 | — | 36189.815 | 5 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 11027.076 | 11479.467 | 11626.019 | — | 35024.401 | 4 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 2437.261 | 9257.712 | 9419.056 | — | 22293.53 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | 2469.108 | — | — | — | 11494.254 | 1 | 1 | 1 | fail | False | False |
| L5-5 | en-US | — | 17185.957 | 17517.501 | 17669.229 | — | 29698.209 | 5 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 13570.964 | 13899.734 | 14050.081 | — | 28718.298 | 5 | 1 | 1 | fail | False | False |

State success 4/10 measured. Verifier rejected 0/4 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- mail_body_mismatched
