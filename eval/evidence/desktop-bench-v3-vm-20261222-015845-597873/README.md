# hrns desktop text v3 · background · live · vm · 2026-12-21T17:01:46.301204+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c5ea78fce02f649ff4fa3dafdebda61a9c94b55e
Binary SHA-256 `012c71f917bc1e968073cdce640d9dc7ac97e240deb6e47d2f0a453c995cc2ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 6881.323 | 9666.076 | 9851.686 | — | 80231.201 | 24 | 25 | 0 | fail |
| L5-1 | ja-JP | — | 6274.957 | 11649.873 | 11816.457 | — | 85684.197 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 8749.636 | 12932.385 | 13087.476 | — | 41400.362 | 10 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 7880.16 | 13202.204 | 13365.853 | — | 36439.176 | 8 | 10 | 0 | pass |
| L5-3 | en-US | — | 4296.539 | 8326.966 | 8466.79 | — | 35770.901 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 4417.803 | 9969.217 | 10111.276 | — | 39577.363 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 1822.448 | — | — | — | 4055.144 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2173.728 | — | — | — | 4820.093 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 4836.211 | 11557.483 | 11710.421 | — | 32201.516 | 7 | 9 | 0 | pass |
| L5-5 | ja-JP | — | 4989.987 | 13400.05 | 13535.505 | — | 23735.013 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- decision_unavailable

- not_all_requests_checked
