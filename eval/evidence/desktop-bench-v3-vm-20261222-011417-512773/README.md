# hrns desktop text v3 · background + drive · live · vm · 2026-12-21T16:17:12.304562+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f4ae4084babcf6eccae58fd96441b9c7b288613
Binary SHA-256 `202edaa8592fe742a4ac988fb05c67fa780c6646a33971dda13debfd0982bc4c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 10020.729 | 14166.544 | 14517.861 | — | 62260.469 | 17 | 17 | 0 | fail (actor_unavailable) |
| L7-1 (background) | ja-JP | — | 9815.415 | 15366.693 | 15546.181 | — | 88386.884 | 24 | 23 | 0 | fail (completion_unconfirmed) |
| L7-2 (background) | en-US | — | 805.158 | 3340.071 | 3516.674 | — | 64483.665 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 1678.191 | 3856.385 | 3994.013 | — | 69509.347 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 1079.415 | 1743.154 | 9256.469 | — | 9729.116 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 843.588 | 1504.769 | 6225.748 | — | 6706.072 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 6197.194 | 9327.594 | 9571.348 | — | 10583.446 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 4572.11 | 7302.771 | 7573.349 | — | 8563.385 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 5489.036 | — | — | — | 9859.412 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 4484.31 | 7239.13 | 7417.508 | — | 27773.695 | 5 | 6 | 10 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 14517.861 | 15364.004 | 6113.909 | 8538.68 | 62260.469 | — | — | — |
| L7-1 | ja-JP | 15546.181 | 16352.866 | 5878.975 | 9127.05 | 88386.884 | — | — | — |
| L7-2 | en-US | -6524.769 | -2668.613 | 2943.463 | 3287.49 | 64483.665 | 54442.222 | — | — |
| L7-2 | ja-JP | -6039.531 | -2720.02 | 3245.5 | 3562.235 | 69509.347 | 59475.803 | — | — |
| L7-3 | en-US | 9256.469 | 9704.241 | 9227.982 | 9227.982 | 9729.116 | — | 139.742 | — |
| L7-3 | ja-JP | 6225.748 | 6676.202 | 6252.971 | 6252.971 | 6706.072 | — | 113.193 | — |
| L7-4 | en-US | 9571.348 | — | 10189.742 | 10189.742 | 10583.446 | — | — | — |
| L7-4 | ja-JP | 7573.349 | — | 8068.417 | 8068.417 | 8563.385 | — | — | — |
| L7-5 | en-US | — | — | 9144.496 | 9144.496 | 9859.412 | — | — | — |
| L7-5 | ja-JP | 7417.508 | — | 8352.276 | 10843.417 | 27773.695 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- actor_unavailable

- completion_unconfirmed

- confirmation_required

- outside_or_unobserved_canvas_input

- step_limit
