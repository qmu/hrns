# hrns desktop text v4 · background + drive · live · vm · 2026-12-24T00:12:45.023957+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 5676.42 | 6109.675 | 6276.33 | 20443.477 | 20493.468 | 4 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 4062.223 | 4478.139 | 4642.37 | 17504.997 | 17531.179 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 1384.515 | 1790.66 | 1990.372 | 12959.16 | 12979.322 | 10 | 0 | 2 | fail (state or operation mismatch) | False | False |
| L7-2 (background) | ja-JP | — | 1943.869 | 2363.403 | 2582.37 | 12969.77 | 12991.392 | 10 | 0 | 4 | fail (state or operation mismatch) | False | False |
| L7-3 (background) | en-US | — | 9152.311 | 9558.332 | 9865.905 | 18484.391 | 18505.444 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6138.669 | 6545.604 | 6772.453 | 13659.468 | 13680.779 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 22018.063 | 22530.029 | 22760.716 | — | 42559.928 | 5 | 0 | 4 | fail (target_changed) | False | False |
| L7-4 (drive) | ja-JP | — | 3896.701 | 4420.68 | 4622.915 | — | 84609.84 | 8 | 0 | 9 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 7938.364 | 8205.697 | 8351.943 | — | 55911.531 | 8 | 0 | 7 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 4752.42 | 5019.32 | 5161.586 | — | 49331.039 | 7 | 0 | 6 | pass | True | False |

State success 6/10 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 6276.33 | 6566.929 | 896.94 | 3638.108 | 20493.468 | — | — | — |
| L7-1 | ja-JP | 4642.37 | 4913.765 | 866.062 | 2966.259 | 17531.179 | — | — | — |
| L7-2 | en-US | -8010.977 | — | 2011.665 | 3020.704 | 12979.322 | 2977.973 | — | — |
| L7-2 | ja-JP | -7456.632 | — | 2759.154 | 2937.323 | 12991.392 | 2952.39 | — | — |
| L7-3 | en-US | 9865.905 | 10488.19 | 7978.4 | 10240.052 | 18505.444 | — | 744.506 | — |
| L7-3 | ja-JP | 6772.453 | — | 6252.743 | 7142.349 | 13680.779 | — | 660.927 | — |
| L7-4 | en-US | 22760.716 | 23725.422 | 14135.869 | 23472.143 | 42559.928 | — | — | — |
| L7-4 | ja-JP | 4622.915 | 5529.637 | 22076.817 | 56963.641 | 84609.84 | — | — | — |
| L7-5 | en-US | 8351.943 | 8913.955 | 6678.522 | 20944.203 | 55911.531 | — | — | 161.679 |
| L7-5 | ja-JP | 5161.586 | 5861.408 | 7721.627 | 12303.874 | 49331.039 | — | — | 180.349 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed

- state or operation mismatch

- target_changed
