# hrns desktop text v3 · background · live · vm · 2026-12-20T10:07:33.716095+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65f37dd9ccc17e3a34e0a69dfab094aeef23e662
Binary SHA-256 `53428101fbcbde76625b14a43485e7519f5447591689625c4c6e041ef63185d2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 5337.221 | 3 | 3 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | 1688.619 | 1 | 1 | 0 | fail |
| L5-2 | en-US | — | 6245.867 | 7942.099 | 8074.334 | — | 18322.308 | 10 | 10 | 0 | pass |
| L5-2 | ja-JP | — | — | — | — | — | 2950.661 | 1 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 1596.053 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | 3594.225 | 5058.182 | 5192.148 | — | 19867.912 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 1801.199 | 3168.98 | 3291.126 | — | 15217.189 | 7 | 8 | 0 | fail |
| L5-4 | ja-JP | — | 6016.457 | 7506.209 | 7657.634 | — | 48335.452 | 22 | 23 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 3021.053 | 2 | 2 | 0 | fail |
| L5-5 | ja-JP | — | 3815.671 | 5040.596 | 5169.393 | — | 11276.43 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- mode_escalation_required

- not_all_requests_checked

- stopped_before_draft

- unsupported_background
