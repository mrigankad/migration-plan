# Migration plan: orders amount from decimal to integer minor units

## Scope gate
- Source: `orders.amount` (NUMERIC(12,2)), 2.1 billion rows, 380 GB, read at 4,200 requests/s peak.
- Target: `orders.amount_minor` (BIGINT) in the same table, then the old column removed.
- Owner: Orders platform team (lead role: Orders lead). Consumers signed off by Billing owner and Reporting owner.
- Deadline: 30 Mar. Out of scope: the order archive tables and the currency conversion service.

## Current state
- Readers: `GET /orders` API (Orders), invoice job (Billing, nightly), finance export (Reporting).
- Writers: checkout service (Orders), refund job (Billing). Writes at 310/s peak; see the write dashboard.
- Volume source: `SELECT count(*) FROM orders` run on 1 Mar returned 2,104,331,009.

## Target state
- All readers and writers use `amount_minor`. The old column is dropped after 7 days of clean reads.
- Readers accept both shapes during the transition; no reader changes shape in one deploy.

## Phases

### Phase 1: Expand
Entry: migration approved; replica lag under 2 s for 24 h.
Actions: add `amount_minor BIGINT NULL` to `orders`; deploy readers that accept either column.
Verify: `amount_minor` column exists on primary and replica; row count unchanged at 2,104,331,009.
Rollback: revert the reader deploy in under 15 minutes; the new nullable column is left in place and costs nothing.
Owner: Orders platform.

### Phase 2: Dual write
Entry: phase 1 verified.
Actions: checkout and refund jobs write both columns; the old write commits first and is the source of truth. The new write retries 5 times; failures go to `dual_write_failures`.
Verify: for writes in the last hour, `SELECT count(*) FROM orders WHERE amount_minor IS NULL AND created_at > now() - interval '1 hour';` expected 0.
Rollback: set `ORDERS_DUAL_WRITE` to off; under 5 minutes; no data lost because the old column is still written.
Owner: Orders platform, with Billing for the refund job.

### Phase 3: Backfill
Entry: dual write failures at 0 for 24 h.
Actions: backfill `amount_minor = round(amount * 100)` in batches of 10,000 by primary key; checkpoint in `migration_state`; pause if replica lag exceeds 5 s. Re-runs are no-ops because the update filters on `amount_minor IS NULL`.
Verify: `SELECT count(*) FROM orders WHERE amount_minor IS NULL;` expected 0 at the end of the run.
Rollback: stop the backfill job; the new column can be cleared with `UPDATE orders SET amount_minor = NULL` in batches; about 6 hours at this volume.
Owner: Orders platform.

### Phase 4: Verify and shadow reads
Entry: backfill complete.
Actions: compare totals per day for 30 days; run the new read path in shadow on 5% of `GET /orders` and log mismatches. The shadow read never changes the response.
Verify: daily totals match with expected difference 0; shadow mismatch rate stays under 0.1% for 48 h.
Rollback: turn shadow reads off; under 1 minute; no user impact.
Owner: Orders platform with Reporting.

### Phase 5: Read cutover
Entry: phase 4 gates met; go decision recorded.
Actions: flag `ORDERS_READ_NEW` ramps 1%, 10%, 50%, 100% with holds of 2 h, 24 h, 24 h.
Verify: at each step, error rate within 0.2% of baseline and p95 within 10% of baseline.
Rollback: set `ORDERS_READ_NEW` to 0%; under 1 minute; no data lost.
Owner: Orders platform, Billing and Reporting informed.

### Phase 6: Write cutover
Entry: phase 5 at 100% for 72 h with no mismatch.
Actions: stop writing the old column; the new column becomes the only write target. The old column is kept and readable.
Verify: `SELECT count(*) FROM orders WHERE amount IS NOT NULL AND created_at > now() - interval '1 hour';` expected 0 after the switch.
Rollback: re-enable the old write with `ORDERS_OLD_WRITE` on; under 5 minutes; rows written during the gap are rebuilt by a backfill job from `amount_minor` that is kept for this purpose.
Owner: Orders platform.

### Phase 7: Contract
Entry: phase 6 stable for 7 days; snapshot taken and restored to a scratch instance in under 60 minutes with the row count matching.
Actions: remove the old column with `ALTER TABLE orders DROP COLUMN amount;` and remove the dual write code.
Verify: `SELECT count(*) FROM orders;` expected 2,104,331,009 plus the rows written since phase 1.
Rollback: restore the snapshot to a new instance; time about 60 minutes; rows written after the snapshot are lost and listed in the ticket.
Owner: Orders platform, approved by Orders lead and Data lead.

## Verification queries
```sql
SELECT count(*) FROM orders;
SELECT count(*) FROM orders WHERE amount_minor IS NULL;
SELECT date_trunc('day', created_at) AS d, sum(amount) AS old_total, sum(amount_minor)/100.0 AS new_total
FROM orders GROUP BY 1 ORDER BY 1 DESC LIMIT 30;
```
Expected results:
- Count matches the source at the end of each phase; expected 2,104,331,009 before the first write-path change.
- Null count expected 0 after backfill.
- Daily totals expected to differ by 0.00 for all 30 days.

## Feature flags
- `ORDERS_DUAL_WRITE`: on for 100% of writers from phase 2.
- `ORDERS_READ_NEW`: 1% for 2 h, 10% for 24 h, 50% for 24 h, 100%.
- `ORDERS_OLD_WRITE`: on until phase 6 gate; off after; kept as a rollback switch.

## Rollback
| Phase | Action | Time | Data at risk |
|---|---|---|---|
| 1 Expand | revert reader deploy | under 15 min | none |
| 2 Dual write | `ORDERS_DUAL_WRITE` off | under 5 min | none |
| 3 Backfill | stop job; clear column in batches | about 6 h | none; column is derived |
| 4 Verify | shadow reads off | under 1 min | none |
| 5 Read cutover | `ORDERS_READ_NEW` 0% | under 1 min | none |
| 6 Write cutover | `ORDERS_OLD_WRITE` on | under 5 min | gap rows rebuilt from new column |
| 7 Contract | restore snapshot to new instance | about 60 min | rows after snapshot, listed |

## Point of no return
Point of no return: phase 7. The drop of `orders.amount` cannot be undone without a restore. It passes only after 7 days of clean reads on the new column, and the Orders lead and Data lead approve in writing.

## Comms
- T-14 days: internal notice to Billing, Reporting and Support with the date and the phase list.
- T-7 days: partner notice by email for the API field `amount` deprecation.
- T-1 day: support macro and status page draft reviewed.
- T0 for phase 5: no notice; the change is invisible at the API. Message owner: Orders lead.
- T+7 days before phase 7: final internal notice with the drop date. Message owner: Data lead.

## Go and no-go
- [ ] Phase 2: dual write failures at 0 for 24 h. Threshold: 0 failures.
- [ ] Phase 3: replica lag under 5 s for the whole backfill. Threshold: 5 s.
- [ ] Phase 4: shadow mismatch under 0.1% for 48 h. Threshold: 0.1%.
- [ ] Phase 5: error rate within 0.2% of baseline at each ramp step. Threshold: 0.2%.
- [ ] Phase 7: snapshot restored with matching count in under 60 min. Threshold: 60 min.

Status: DONE
