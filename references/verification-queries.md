# Verification queries

Write these before the run. Each one has an expected result in the plan, so the run passes or fails on a number. The SQL below is PostgreSQL style; adapt the functions for other engines. Run each query on the primary and on a replica, and note any difference.

## Count checks

Row count on the source and the target, at the same logical point:
```sql
SELECT count(*) FROM orders;
```
Expected: the source count recorded in the plan, plus rows written since that point. Write the arithmetic in the plan so the expected number is exact. Example: 2,104,331,009 at the start, and the run adds the inserts from the dual write window, which the plan states.

Nulls in the new column after backfill:
```sql
SELECT count(*) FROM orders WHERE amount_minor IS NULL;
```
Expected: 0 at the end of the backfill. Run it after the job reports done, not while it runs.

Rows in a window, to check dual write is working:
```sql
SELECT count(*) FROM orders
WHERE created_at > now() - interval '1 hour'
  AND amount_minor IS NULL;
```
Expected: 0. A non-zero result is a dual write failure; check `dual_write_failures`.

## Checksum checks

Per-partition totals, so a count match cannot hide a value error:
```sql
SELECT date_trunc('day', created_at) AS d,
       sum(amount) AS old_total,
       sum(amount_minor) / 100.0 AS new_total,
       sum(amount) - sum(amount_minor) / 100.0 AS diff
FROM orders
GROUP BY 1
ORDER BY 1 DESC
LIMIT 30;
```
Expected: diff is 0.00 for every day in the window. Write the window in the plan, such as the last 30 days.

Hash of ordered keys for a sample, for exact row matching across stores:
```sql
SELECT md5(string_agg(id::text || ':' || amount_minor::text, ',' ORDER BY id))
FROM orders
WHERE id BETWEEN 1 AND 1000000;
```
Expected: the same hash on the source (computed from the old column with the same rule) and the target. Use ranges so the query finishes; record the ranges and the hash in the plan.

## Sample diff

Pick a random sample of keys and compare full rows:
```sql
SELECT id, amount, amount_minor
FROM orders TABLESAMPLE SYSTEM (0.01)
WHERE amount IS NOT NULL
  AND amount_minor IS DISTINCT FROM round(amount * 100)::bigint;
```
Expected: zero rows. Any row returned is a mismatch; list the ids in the ticket and stop the phase until they are explained.

## Reconciliation

A reconciliation job runs on a schedule and writes a report. State in the plan:
- the schedule (for example, hourly during backfill, daily after),
- the report location,
- the threshold that pages someone (for example, any difference above 0),
- the owner who reads it.

## Shadow mismatch rate

Shadow reads log each mismatch. The rate is the mismatch count over the compared count:
```sql
SELECT count(*) FILTER (WHERE mismatch) * 100.0 / count(*) AS mismatch_pct
FROM shadow_read_log
WHERE logged_at > now() - interval '48 hours';
```
Expected: under the threshold in the plan, such as 0.1%.

## Reading the results
- A count mismatch means rows are missing or extra. Check the dual write failure table first, then the backfill checkpoint.
- A checksum mismatch with equal counts means values differ. Check rounding and the conversion rule before rerunning anything.
- A shadow mismatch means the read logic differs. Check sort order, filters and time zones.
- Every failed query is written in the run log with the time, the output and the decision taken. A rerun is a new entry, not an edit.
