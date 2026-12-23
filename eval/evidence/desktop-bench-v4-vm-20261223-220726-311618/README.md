# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T13:07:53.534328+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 889.068 | 1010.324 | 1238.833 | — | 4186.591 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 754.947 | 802.765 | 1037.039 | — | 3369.877 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 784.456 | 836.509 | 993.719 | — | 1858.069 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 568.537 | 583.652 | 729.011 | — | 1542.115 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 519.984 | 638.924 | 887.919 | — | 4759.92 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 954.915 | 1115.453 | 1342.714 | — | 5483.624 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 491.324 | 502.454 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 488.785 | 503.046 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 780.958 | — | — | — | 4942.609 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 780.452 | — | — | — | 5152.138 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 62.04 | — |
| L6-2 | ja-JP | 53.733 | — |
| L6-5 | en-US | — | 223.058 |
| L6-5 | ja-JP | — | 374.011 |
