# hrns desktop text v4 · background + drive · offline · vm · 2026-12-24T00:01:42.923217+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1332.505 | 1341.528 | 1523.467 | — | 9343.89 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1402.81 | 1404.917 | 1584.269 | — | 9620.555 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 704.874 | 750.383 | 916.959 | 10343.965 | 10358.185 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 605.616 | 656.2 | 792.339 | 10313.287 | 10324.796 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9161.782 | 9177.686 | 9456.873 | — | 9943.644 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6118.875 | 6134.472 | 6365.193 | — | 6829.952 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 557.309 | 628.56 | 844.823 | — | 3770.478 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 526.404 | 602.107 | 801.595 | — | 3740.527 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 605.818 | 645.583 | 860.384 | — | 5453.352 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 508.719 | 538.869 | 743.163 | — | 5789.47 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1523.467 | 2050.4 | 851.825 | 948.211 | 9343.89 | — | — | — |
| L7-1 | ja-JP | 1584.269 | 2145.886 | 854.665 | 977.735 | 9620.555 | — | — | — |
| L7-2 | en-US | -9088.512 | -6910.544 | 2798.013 | 4054.722 | 10358.185 | 352.714 | — | — |
| L7-2 | ja-JP | -9220.211 | -6904.397 | 2833.305 | 4052.389 | 10324.796 | 312.246 | — | — |
| L7-3 | en-US | 9456.873 | 9931.687 | 840.771 | 8714.503 | 9943.644 | — | 340.838 | — |
| L7-3 | ja-JP | 6365.193 | 6818.796 | 1109.724 | 1138.891 | 6829.952 | — | 262.116 | — |
| L7-4 | en-US | 844.823 | 1738.184 | 1119.921 | 1469.394 | 3770.478 | — | — | — |
| L7-4 | ja-JP | 801.595 | 1541.079 | 1281.741 | 1290.168 | 3740.527 | — | — | — |
| L7-5 | en-US | 860.384 | 1544.452 | 786.636 | 1171.955 | 5453.352 | — | — | 55.08 |
| L7-5 | ja-JP | 743.163 | 1424.35 | 840.566 | 1131.708 | 5789.47 | — | — | 85.174 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
