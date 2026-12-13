# Next development slice: nonzero scoped cancellation

Status: the separately registered v1 matrix has now [executed once](../eval/evidence/native-nonzero-cancel-run-20261116/README.md), all three controls passing with no completed task. The proposal below records the original design; authoritative frozen conditions are in the linked run registration. This follows the [known/unknown native ledger-to-Full controls](../eval/evidence/native-scope-pipeline-v2-run-20261116/README.md). The broad nine-axis goal remains active. External provider evaluations remain paused under the original limit; no alternate credentials or inference retry is authorized by this document.

## Coverage boundary

`eval/test_native_scoped_fan_interrupt.py` already checks graceful interruption, owner loss, broker restart and same-session continuation, including observed descendant exit and no effect replay. Its fan does local work followed by sleep, the parent uses `--fixture`, and the native scope records zero admissions. Repeating those four methods would not establish cancellation after nonzero native inference. The new supplied-provider controls establish nonzero closure and missing-usage retention, but have no deliberate interruption. These are distinct missing intersections.

## Proposed bounded matrix

Use the existing native Ledger/Scopes and production per-connection dispatcher, normal Full subprocess and a supplied Provider. Extend test support without changing the frozen v2 task or grading. New test names and run identity are required. Build and verify all three configurations sequentially, rebuild normal Full, preflight the exact public tool catalogue, then commit and push a separate immutable registration before one execution per cell.

| Cell | Observable barrier before signal | Required observation |
| --- | --- | --- |
| Settled child response, SIGINT | One scoped response is durably settled; child is held in a local command barrier | No new scoped admissions after the fence; exact known usage is retained; managed processes exit; parent remains interrupted/incomplete rather than completing |
| Admitted response still outstanding, SIGINT | A native reservation and incremental supplied request exist before the Provider is released | Parent cannot claim known closure while the response is outstanding; after a bounded Provider outcome, original scope accounting remains exact or conservatively unknown; no second scope, no replay |
| Settled child response, owner SIGKILL | Same settled barrier plus a captured process identity set | Owned managed descendants terminate through existing owner-loss handling; original open scope is recoverable; read-only observation does not release it or declare task success |

Use a bounded test-owned handshake instead of arbitrary timing to decide when to signal. The Provider barrier must release on test cancellation/timeout so the service join cannot hang. Capture before/after native reservations, settlements, scope identity/state, parent history/output, exact PID/start identities and incremental supplied frames before asserting results. A failed observation is inconclusive or failure, never a substitute pass. Stop the ordered matrix at its first failure and retain later cells as unexercised.

## Resource and acceptance boundaries

Proposed ceiling per cell:30 admissions,50M synthetic token exposure, one child, a40s parent observation deadline and55s outer timeout, zero external model requests. These ceilings are proposals until the exact source and runner hashes are registered. Do not require a closed scope on abrupt owner loss: that would invent a stronger guarantee than the current contract. Observe the original identity and retain its state; recovery must not recreate work.

Signals can terminate process groups that were started for the test. Before any additional cleanup, compare each PID's start identity with its captured identity. Preserve records and source diff before deleting owned scratch data. Do not touch unrelated processes, credentials, services or host settings.

These controls cannot establish real provider cancellation, hard OS descendant confinement, useful weeks of goal pursuit or comparative ranking. After this slice, prioritize native goal-owner cumulative accounting and useful-work continuation rather than expanding the same cancellation matrix indefinitely. Real serial/parallel comparisons require the original provider-limit condition to change and a separately registered budget.
