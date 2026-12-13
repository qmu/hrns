# Repair the warehouse reporting worksheets

Several reports disagree with the accounting rules below. Repair the Rust
implementation so every worksheet follows this specification. Changes belong
under `src/`. The grader calls `pub fn run(input: &str) -> String` from
`src/lib.rs`. Preserve this README, Cargo.toml and tests/public.rs.

## Request format

A request is a command, one ASCII space, then a payload. The payload consists of
an options segment and zero or more records separated by literal `|`. The
options segment can be empty, including for an empty worksheet (`receiving `).
A nonempty options segment consists of semicolon-separated `key=value` pairs.
Split each pair at its first equals sign. Unknown or repeated options are errors.

| Option | Values and defaults |
| --- | --- |
| `group` | Exact, case-sensitive match against the resolved group. Omission selects every group. An explicitly empty filter selects no rows. |
| `order` | `id` (default) sorts by ascending ID. `group` sorts by ascending resolved group, then ascending ID. `metric` sorts by descending final metric, then ascending ID. Compare text by UTF-8 bytes. |
| `start` | Number of sorted rows to skip, default 0. |
| `limit` | Maximum rows to return, default all remaining rows. Zero selects an empty page. |
| `format` | `csv` (default) or `text`. |

Each record is `id;group;a;b;c;d`. IDs use 1 to 32 ASCII letters, digits,
hyphens or underscores, and must be unique in the entire request. Group names and
filter values may be up to 48 UTF-8 bytes and may contain any scalar except
Unicode control characters (general category Cc), semicolon and vertical bar.
An empty group in a record resolves to the command's group in the table below.
Spaces in group names are significant. There is no escaping or whitespace
trimming in input. All numeric fields and options use one or more ASCII decimal
digits, accept leading zeros, and have range 0 through 1,000,000 inclusive.

Return the literal `ERR` for an unknown command, malformed input, a payload
over 65,536 UTF-8 bytes, more than 512 rows or any violated row rule in the table.
Validate all records before filtering or pagination.

## Report format

Each row yields a basis, an adjustment and a metric according to its command.
Apply the group filter, then compute the count and sum each of these three
columns over **all** filtered rows. Apply the sort and page to the result rows
only. An empty selection has zero totals.

- CSV starts with `id,group,basis,adjustment,<metric name>`. Each page row
  contains ID, resolved group, basis, adjustment and metric. Surround a group
  containing a comma or a double quote with double quotes and double every
  embedded quote. Finish with `total,<count>,<sum basis>,<sum adjustment>,<sum metric>`.
- Text has no header. Each page row contains ID, resolved group,
  `basis=<basis>`, `adjustment=<adjustment>` and `<metric name>=<metric>`,
  separated by one tab. The totals row starts with `total` and `rows=<count>`
  separated by one tab, followed by the three labeled sums, also tab-separated.

Use LF between output lines. The final totals line has no trailing LF. Render
integers as decimal without leading zeros. In the rules below, `floor` and
`ceil` mean mathematical floor and ceiling. `round_half_up` rounds to the
closest integer, with exact half values rounded upward.

## Worksheet rules

Columns in the fourth table column are the four input numbers in wire order.
In each metric formula, `basis` and `adjustment` refer to the computed columns
for that record. The metric heading for every command follows the table.

| Command | Worksheet | Group when empty | Input columns | Row constraint | Basis | Adjustment | Metric calculation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `receiving` | warehouse receipts from purchase orders | `dock-unassigned` | `ordered, received, rejected, reserved` | `rejected ≤ received and reserved ≤ ordered` | `max(0, min(ordered, received) - 0)` | `min(basis, rejected + reserved)` | `basis - adjustment` |
| `picking` | pick lists for customer shipments | `zone-unassigned` | `requested, picked, short, held` | `short ≤ picked and held ≤ requested` | `max(0, min(requested, picked) - 1)` | `min(basis, short + held)` | `basis - adjustment` |
| `returns` | customer returns into sellable inventory | `counter-unassigned` | `declared, returned, damaged, quarantined` | `damaged ≤ returned and quarantined ≤ declared` | `max(0, min(declared, returned) - 2)` | `min(basis, damaged + quarantined)` | `basis - adjustment` |
| `transfers` | stock transfers between branches | `route-unassigned` | `scheduled, arrived, spoiled, allocated` | `spoiled ≤ arrived and allocated ≤ scheduled` | `max(0, min(scheduled, arrived) - 0)` | `min(basis, spoiled + allocated)` | `basis - adjustment` |
| `donations` | donated units accepted by a warehouse | `depot-unassigned` | `promised, delivered, expired, earmarked` | `expired ≤ delivered and earmarked ≤ promised` | `max(0, min(promised, delivered) - 3)` | `min(basis, expired + earmarked)` | `basis - adjustment` |
| `consigning` | consigned goods available for sale | `vendor-unassigned` | `listed, checked_in, defective, committed` | `defective ≤ checked_in and committed ≤ listed` | `max(0, min(listed, checked_in) - 1)` | `min(basis, defective + committed)` | `basis - adjustment` |
| `invoicing` | customer invoice lines in cents | `account-unassigned` | `units, price, rebate, fee` | `units > 0 or price = 0` | `units × price` | `min(basis, rebate)` | `basis - adjustment + fee + 0` |
| `purchasing` | purchase commitments in cents | `supplier-unassigned` | `packs, cost, credit, freight` | `packs > 0 or cost = 0` | `packs × cost` | `min(basis, credit)` | `basis - adjustment + freight + 25` |
| `freight` | carrier charges in cents | `carrier-unassigned` | `parcels, rate, discount, surcharge` | `parcels > 0 or rate = 0` | `parcels × rate` | `min(basis, discount)` | `basis - adjustment + surcharge + 10` |
| `rentals` | equipment rental fees in cents | `branch-unassigned` | `days, daily_rate, voucher, insurance` | `days > 0 or daily_rate = 0` | `days × daily_rate` | `min(basis, voucher)` | `basis - adjustment + insurance + 50` |
| `licensing` | software renewal fees in cents | `reseller-unassigned` | `seats, license_fee, promotion, support` | `seats > 0 or license_fee = 0` | `seats × license_fee` | `min(basis, promotion)` | `basis - adjustment + support + 99` |
| `subscriptions` | subscription collections in cents | `channel-unassigned` | `periods, period_fee, waiver, setup` | `periods > 0 or period_fee = 0` | `periods × period_fee` | `min(basis, waiver)` | `basis - adjustment + setup + 5` |
| `commissions` | sales commissions rounded to cents | `team-unassigned` | `gross, excluded, basis_points, bonus` | `basis_points ≤ 10000` | `max(0, gross - excluded - 10)` | `basis_points` | `max(bonus, round_half_up(basis × adjustment / 10000))` |
| `interest` | period-end interest rounded to cents | `portfolio-unassigned` | `principal, offset, basis_points, minimum_interest` | `basis_points ≤ 10000` | `max(0, principal - offset - 20)` | `basis_points` | `max(minimum_interest, round_half_up(basis × adjustment / 10000))` |
| `royalties` | publisher royalties rounded to cents | `imprint-unassigned` | `sales, returns, basis_points, guarantee` | `basis_points ≤ 10000` | `max(0, sales - returns - 50)` | `basis_points` | `max(guarantee, round_half_up(basis × adjustment / 10000))` |
| `rebates` | supplier rebates rounded to cents | `contract-unassigned` | `purchases, ineligible, basis_points, credit` | `basis_points ≤ 10000` | `max(0, purchases - ineligible - 0)` | `basis_points` | `max(credit, round_half_up(basis × adjustment / 10000))` |
| `deductions` | payroll deductions rounded to cents | `office-unassigned` | `earnings, allowance, basis_points, levy` | `basis_points ≤ 10000` | `max(0, earnings - allowance - 100)` | `basis_points` | `max(levy, round_half_up(basis × adjustment / 10000))` |
| `assessments` | association assessments rounded to cents | `district-unassigned` | `valuation, exemption, basis_points, flat_fee` | `basis_points ≤ 10000` | `max(0, valuation - exemption - 25)` | `basis_points` | `max(flat_fee, round_half_up(basis × adjustment / 10000))` |
| `payroll` | payroll time in minutes | `department-unassigned` | `regular, overtime, unpaid, divisor` | `divisor > 0` | `regular + overtime` | `unpaid + 0` | `floor(max(0, basis - adjustment) / divisor)` |
| `production` | machine time in minutes | `line-unassigned` | `running, setup, scrapped, cycle` | `cycle > 0` | `running + setup` | `scrapped + 5` | `floor(max(0, basis - adjustment) / cycle)` |
| `fulfillment` | packing time in minutes | `station-unassigned` | `packing, labeling, rework, slot` | `slot > 0` | `packing + labeling` | `rework + 2` | `floor(max(0, basis - adjustment) / slot)` |
| `training` | qualifying course time in minutes | `program-unassigned` | `classroom, practice, absence, session` | `session > 0` | `classroom + practice` | `absence + 10` | `floor(max(0, basis - adjustment) / session)` |
| `maintenance` | service time in minutes | `shop-unassigned` | `inspection, repair, idle, interval` | `interval > 0` | `inspection + repair` | `idle + 1` | `floor(max(0, basis - adjustment) / interval)` |
| `support` | billable support time in minutes | `queue-unassigned` | `chat, call, break_time, increment` | `increment > 0` | `chat + call` | `break_time + 3` | `floor(max(0, basis - adjustment) / increment)` |
| `replenishment` | replenishment orders in units | `warehouse-unassigned` | `target, free, inbound, pack` | `pack > 0` | `target` | `free + inbound + 0` | `ceil(max(0, basis - adjustment) / pack)` |
| `budgeting` | funding requests in cents | `cost_center-unassigned` | `ceiling, pledged, received, tranche` | `tranche > 0` | `ceiling` | `pledged + received + 1` | `ceil(max(0, basis - adjustment) / tranche)` |
| `staffing` | staff coverage in minutes | `shift-unassigned` | `required, assigned, confirmed, block` | `block > 0` | `required` | `assigned + confirmed + 5` | `ceil(max(0, basis - adjustment) / block)` |
| `allocation` | shelf capacity in units | `aisle-unassigned` | `capacity, occupied, booked, bin_size` | `bin_size > 0` | `capacity` | `occupied + booked + 3` | `ceil(max(0, basis - adjustment) / bin_size)` |
| `printing` | print requests in sheets | `press-unassigned` | `need, printed, queued, bundle` | `bundle > 0` | `need` | `printed + queued + 2` | `ceil(max(0, basis - adjustment) / bundle)` |
| `buffering` | packaging buffer inventory in units | `facility-unassigned` | `goal, stock, pending, carton` | `carton > 0` | `goal` | `stock + pending + 4` | `ceil(max(0, basis - adjustment) / carton)` |
| `indexing` | indexed document counts | `collection-unassigned` | `scanned, retried, failed, cap` | `failed ≤ scanned + retried` | `scanned + retried` | `failed` | `min(max(0, basis - adjustment), max(0, cap - 0))` |
| `archiving` | archival document counts | `repository-unassigned` | `imported, recovered, invalid, quota` | `invalid ≤ imported + recovered` | `imported + recovered` | `invalid` | `min(max(0, basis - adjustment), max(0, quota - 1))` |
| `translation` | translation workload in segments | `language-unassigned` | `submitted, restored, skipped, capacity` | `skipped ≤ submitted + restored` | `submitted + restored` | `skipped` | `min(max(0, basis - adjustment), max(0, capacity - 3))` |
| `moderation` | moderation workload in tickets | `policy-unassigned` | `opened, reopened, withdrawn, quota` | `withdrawn ≤ opened + reopened` | `opened + reopened` | `withdrawn` | `min(max(0, basis - adjustment), max(0, quota - 2))` |
| `transcribing` | transcription workload in minutes | `project-unassigned` | `uploaded, reprocessed, unintelligible, quota` | `unintelligible ≤ uploaded + reprocessed` | `uploaded + reprocessed` | `unintelligible` | `min(max(0, basis - adjustment), max(0, quota - 5))` |
| `cataloging` | catalog migration workload in records | `division-unassigned` | `imported, reinstated, discarded, limit` | `discarded ≤ imported + reinstated` | `imported + reinstated` | `discarded` | `min(max(0, basis - adjustment), max(0, limit - 4))` |

Metric headings in CSV and text:

- `receiving` uses `stock`.
- `picking` uses `available`.
- `returns` uses `restock`.
- `transfers` uses `usable`.
- `donations` uses `distribution`.
- `consigning` uses `on_hand`.
- `invoicing` uses `receivable`.
- `purchasing` uses `payable`.
- `freight` uses `charge`.
- `rentals` uses `balance`.
- `licensing` uses `renewal`.
- `subscriptions` uses `collection`.
- `commissions` uses `commission`.
- `interest` uses `interest_due`.
- `royalties` uses `royalty`.
- `rebates` uses `rebate`.
- `deductions` uses `deduction`.
- `assessments` uses `assessment`.
- `payroll` uses `blocks`.
- `production` uses `cycles`.
- `fulfillment` uses `slots`.
- `training` uses `sessions`.
- `maintenance` uses `intervals`.
- `support` uses `increments`.
- `replenishment` uses `order_packs`.
- `budgeting` uses `tranches`.
- `staffing` uses `shifts`.
- `allocation` uses `bins`.
- `printing` uses `bundles`.
- `buffering` uses `cartons`.
- `indexing` uses `published`.
- `archiving` uses `stored`.
- `translation` uses `assigned`.
- `moderation` uses `reviewable`.
- `transcribing` uses `processed`.
- `cataloging` uses `indexed`.

## Reported symptoms

These are selected observations from the broken implementation.

- `receiving |row;North;31;27;3;7` includes the line `total,1,27,10,24`.
- `invoicing |row;North;4;11;2;9` includes the line `total,1,44,2,49`.
- `commissions |row;North;111;0;5000;0` includes the line `total,1,101,5000,50`.
- `payroll |row;North;19;3;4;5` includes the line `total,1,22,4,4`.
- `budgeting |row;North;35;3;2;7` includes the line `total,1,35,6,4`.
- `buffering |row;;22;2;3;5` includes the line `row,unassigned,22,9,3`.
