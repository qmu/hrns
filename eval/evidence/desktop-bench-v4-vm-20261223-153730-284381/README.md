# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T06:38:03.534529+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1514.773 | 1652.792 | 1888.164 | — | 4275.303 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 794.684 | 920.274 | 1204.043 | — | 3618.522 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 728.414 | 745.825 | 922.338 | — | 1814.335 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 602.123 | 696.752 | 855.179 | — | 1903.325 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1061.636 | 1246.268 | 1474.965 | — | 6024.325 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1026.826 | 1124.622 | 1366.878 | — | 5198.439 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 626.7 | 640.604 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 543.724 | 556.257 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 812.293 | — | — | — | 5146.161 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 903.306 | — | — | — | 5210.013 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 70.442 | — |
| L6-2 | ja-JP | 112.735 | — |
| L6-5 | en-US | — | 339.79 |
| L6-5 | ja-JP | — | 287.558 |
