# Phase patterns

The standard sequence for a data or system migration. Skip a phase only with a written reason in the plan. Each phase below has the same four lines: entry, actions, verify, rollback.

## The sequence at a glance
1. Expand: add the new shape beside the old one. Nothing reads the new shape yet.
2. Dual write: every write goes to both shapes. The old write is the source of truth.
3. Backfill: copy the existing rows to the new shape in batches.
4. Verify and shadow read: prove the copies agree, before any user sees the new path.
5. Read cutover: move reads to the new shape with a flag ramp.
6. Write cutover: stop writing the old shape. The old shape stays readable.
7. Contract: remove the old shape and the dual write code. The point of no return sits here or just before.

## Expand and contract
The rule: no step removes something that a running reader or writer still uses.

Expand copies are additive. Add a nullable column or a new table. Deploy readers that accept both shapes. Nothing is removed.

Contract is the only phase that removes. It runs after the cutover has been stable for a stated period. Write the period as a number, such as 7 days with zero reads of the old shape in the access log.

Before and after:
- Before: "Rename `amount` to `amount_minor` in the next release."
- After: "Expand: add `amount_minor`. Cutover: flag. Contract, 7 days later: drop `amount`."

## Dual write versus backfill
Two ways to fill the new shape. Most plans need both.

Dual write covers new writes. From the moment it is on, every new row has both shapes. Rules:
- Commit the old write first. The old store stays the source of truth until cutover.
- Retry the new write a fixed number of times, then record the failure with the row key.
- Alert on failures that stay. Count them daily and reconcile.
- Make the new write idempotent by key, so a retry cannot double a row.

Backfill covers existing rows. Rules:
- Batch by primary key, not by time, so the job can restart from a checkpoint.
- Store the last key processed in a state table.
- Throttle on replica lag. State the threshold in seconds.
- Filter the update so a second run changes nothing (for example, `WHERE new_col IS NULL`).
- Expect the backfill to finish later than planned. Write the rate in rows per second and the total time.

Order matters. Start dual write first, then backfill, so rows written during the backfill are not missed. A row written after the backfill passes its key is covered by dual write.

## Shadow reads
A shadow read runs the new read path next to the old one and compares the answers. The user always gets the old answer during shadow.

Setup:
- Sample a fixed percentage of requests, such as 5%.
- Compare the normalised result, not the raw bytes. Name the fields that are compared and the ones ignored.
- Log each mismatch with the key and both values.
- Set a threshold in percent and a window, such as under 0.1% for 48 hours.

Shadow reads find the bugs the count checks cannot: rounding, sort order, missing filters, and time zones.

## Feature flag ramp
A flag moves a percentage of traffic or a named cohort to the new path.

Ramp shape: 1%, 10%, 50%, 100%. Each step has:
- a hold time in hours,
- a metric gate with a threshold,
- the rollback action, which is setting the flag to the previous value.

Cohort first: internal accounts or a low-value tenant group before any percentage. Write the cohort rule in the plan, not in a chat message.

Keep the flag after cutover for the length of the contract window. Removing the flag early removes the way back.

## Phase text to copy
```
### Phase N: <name>
Entry: <the check that must pass before this phase starts>
Actions: <what changes, in order>
Verify: <the query or metric, and the expected value>
Rollback: <the exact action, how long it takes, and the data at risk>
Owner: <role>
```
