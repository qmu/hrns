# Known-family event variant: cobalt-jade-v1

This is new data in the exposed stock-v1 task family, not a holdout or evidence
of generalization. The seed, public tests, semantic grader cases, stage contracts,
native operating schedule and resource envelope are unchanged. No additional
minimum-test count is claimed or enforced by this variant.

Stage zero intentionally combines CRLF, ASCII whitespace-only blank lines,
leading zeros and normalized idempotent replay. Later stages preserve previous
entries while adding SHIP/RELEASE, COUNT, invalid-backup rejection and recovery.
Final expected report: cobalt,12,2,10 and jade,7,4,3 (each followed by LF).

Future plans must explicitly set `event_variant` to `cobalt-jade-v1`; omission
selects the original events. The runner manifest covers these bytes. This is
an exposed-family input. [Isolated/native wire qualification](../../../../evidence/stock-cobalt-jade-native-20261113/README.md)
passes on synthetic responses. Its [single registered model attempt](../../../../evidence/native-cobalt-jade-pilot-20261113/conclusion.md)
is closed without acceptance: no functional checkpoint grade/later event, unknown
writeback. Do not repeat this example until green. Any future model trial still
requires a new finite pushed registration matching its sources and conditions.

Trusted reference replay (choose a new output directory):

```sh
python3 -m eval.sustained_goal.stock_task_v1.qualify_events --variant cobalt-jade-v1 --out NEW_DIRECTORY
```
