# hrns desktop text v3 · background · live · vm · 2026-12-22T07:22:57.471256+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbd191573129d00b0bf2f9bc7e11b3c4f6f1e6a5
Binary SHA-256 `41b5965628559defd11a656a8ba77e9315480a24a70b301b24dd3bfd1073d29d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 4908.666 | 7294.263 | 7465.904 | — | 60673.837 | 24 | 25 | 0 | fail |
| L5-1 | ja-JP | — | 4108.069 | 6676.111 | 6868.619 | — | 58810.132 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 7508.906 | 11155.216 | 11299.427 | — | 26473.082 | 8 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 6719.857 | 10293.516 | 10426.189 | — | 27381.626 | 8 | 10 | 0 | pass |
| L5-3 | en-US | — | 2887.548 | 5949.059 | 6077.733 | — | 25302.943 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 3195.249 | 6213.302 | 6344.24 | — | 42688.543 | 14 | 12 | 0 | fail |
| L5-4 | en-US | — | 1844.812 | 4735.433 | 4887.913 | — | 47049.547 | 18 | 17 | 0 | fail |
| L5-4 | ja-JP | — | 1745.679 | 4474.756 | 4630.926 | — | 42715.855 | 16 | 15 | 0 | fail |
| L5-5 | en-US | — | 5388.75 | 8561.111 | 8692.253 | — | 15535.688 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | 4822.802 | 7755.384 | 7892.044 | — | 16490.706 | 6 | 7 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- confirmation_required

- decision_unavailable
