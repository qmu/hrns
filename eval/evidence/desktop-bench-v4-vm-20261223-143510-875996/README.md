# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T05:35:43.418446+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1014.966 | 1142.759 | 1392.812 | — | 3734.61 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 651.321 | 760.492 | 996.505 | — | 3309.725 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 608.151 | 626.945 | 790.374 | — | 1717.709 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 755.094 | 772.936 | 974.108 | — | 1853.624 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1145.224 | 1298.447 | 1525.317 | — | 5781.192 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 537.268 | 578.109 | 811.94 | — | 4496.494 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 528.424 | 543.971 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 545.472 | 557.584 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 884.009 | — | — | — | 5308.219 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 739.883 | — | — | — | 4973.787 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 77.954 | — |
| L6-2 | ja-JP | 66.001 | — |
| L6-5 | en-US | — | 331.061 |
| L6-5 | ja-JP | — | 297.613 |
