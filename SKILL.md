---
name: migration-plan
description: |
  Plans a system or data migration the way a careful platform engineer does: expand before contract, dual write with reconciliation, batched backfill, count and checksum verification, shadow reads, a feature flag ramp, a rollback for every phase and a marked point of no return.
  Use it when a table, store, service, schema or API is being replaced, or when data must move to a new shape or location without downtime.
  Trigger phrases: "migration plan", "expand and contract", "backfill plan", "dual write", "cutover plan", "shadow reads", "point of no return", "how do we move this table".
  Ships scripts/check_migration_plan.py, which validates a migration plan markdown for phase order, rollback per phase, verification counts, flag ramp, the point of no return, destructive steps, comms and go/no-go gates.
metadata:
  version: "1.0.0"
---

# Migration plan

## Why it exists
Most migration failures happen in the middle. The new store is filled, the old one is half-trusted, a read path flips for everyone at once, and nobody can say how to get back or which step cannot be undone. A good plan makes every phase small, verifiable and reversible until one named step, the point of no return, and it writes the way back before the way forward. This skill makes that structure mandatory so a reviewer can check it in minutes.

Three habits carry most of the value:
- **Reversible until marked.** Every phase before the point of no return has a rollback that a person can run in minutes.
- **Count before you trust.** A migration is verified by numbers that were written down before the run, not by a dashboard that looks right.
- **Ramp, do not flip.** Traffic and writes move in steps with a hold and a check at each step.

## Working rules
- Write the plan before the first copy or the first schema change. A plan drafted after a run describes what happened, not what was intended.
- Every number has a source or a command. "Lots of rows" is not a volume.
- Each phase has an owner by role, an entry check, a rollback and a verification with an expected value.
- Destructive steps come after the point of no return, never before it, and only after a restore has been tested.
- Use plain words. No em or en dashes.

### Questions this role asks before planning
- How many rows, bytes and requests per second does the source handle today?
- Which readers and writers depend on the old shape, and who owns each one?
- What is the first step that cannot be undone, and who approves it?
- How will we know the new copy is right, by a count we wrote down in advance?
- What does a user see during each phase, and what does a partner see?

### Red flags in a migration plan
Each one is a finding unless the plan answers it in the same phase:
- "big bang", "switch everyone over on Friday", "downtime is fine" with no number
- "no rollback needed", "rollback is not possible", "it is additive" for a change that rewrites rows
- "we will fix the data later" or "trust the backfill"
- a DROP, TRUNCATE or bulk DELETE before the point of no return
- "should be fine", "looks right in the dashboard", "tested on staging" with no count

## How to work
1. **Scope gate.** Confirm this is a data or system move, not a code refactor. Record the source, target, row count or size, owner, deadline and what is out of scope. If there is no volume, measure it first.
2. **Map the readers and writers.** List each consumer of the old shape with its owner and how it will switch.
3. **Lay out the phases.** Expand, dual write or backfill, verify, shadow read, cutover of reads, cutover of writes, contract. Skip a phase only with a written reason.
4. **Write each phase** with an entry check, actions, a verification with an expected value, a rollback and an owner.
5. **Write the verification queries** before the run, with the expected numbers.
6. **Mark the point of no return** on a single line, and state the approval that allows it.
7. **Plan the flag ramp** with percentages, hold times and the metric gate at each step.
8. **Plan comms** with the audience, channel and time for each notice.
9. **Check and fix.** Save the plan as `migration.md` and run `python -I scripts/check_migration_plan.py migration.md`. Fix every FAIL. Decide each WARN and write down why it stays. Run again until there are no FAILs and the score is at least 90.
10. **Report status** as the last line of the plan: `Status: DONE`, `Status: DONE_WITH_CONCERNS` or `Status: BLOCKED`.

## Output spec
A migration plan in markdown with these sections in this order:
- Title (level 1 heading)
- `## Scope gate`: source, target, rows or bytes, owner, deadline, out of scope
- `## Current state`: readers, writers, volumes and rates, each with its source
- `## Target state`: the new shape or location and the readers that move
- `## Phases`: `### Phase N: name` blocks in order, each with Entry, Actions, `Verify:` with an expected value, `Rollback:` and Owner
- `## Verification queries`: SQL or commands in code blocks, each with its expected result
- `## Feature flags`: flag names in backticks and the ramp, as percentages with hold times
- `## Rollback`: one row per phase with the action, its time and any data at risk
- `## Point of no return`: one line `Point of no return: phase N`, the gate, and the approver
- `## Comms`: audience, channel, time relative to the change, and the message owner
- `## Go and no-go`: checkboxes, each with its metric and threshold
- Last line: `Status: DONE`, `Status: DONE_WITH_CONCERNS` or `Status: BLOCKED`

## 1. Scope the migration with numbers
Trigger: a migration is requested.
Do: write source, target, row count, bytes, owner and deadline, and what is excluded.
Good: "orders: 2.1 billion rows, 380 GB, owner Orders platform, out of scope: order archive."
Bad: "Move the database."

## 2. Expand before you contract
Trigger: a column, table, endpoint or service is being replaced.
Do: add the new shape next to the old one, deploy readers that accept both, and remove the old shape only in the final phase.
Good: add `amount_minor` beside `amount`; both written for 14 days before contract.
Bad: rename a column in a single deploy.

## 3. Backfill in batches with a checkpoint
Trigger: existing rows must reach the new shape.
Do: batch by primary key, store the last key, pause when replica lag passes a threshold, and make a re-run a no-op.
Good: "10,000 rows per batch; checkpoint in `migration_state`; pause if replica lag exceeds 5 s."
Bad: one UPDATE across 2.1 billion rows.

## 4. Dual write only with a failure record
Trigger: old and new stores both take writes during a phase.
Do: commit the old write first as source of truth, retry the new write, record failures, and alert on any failure that stays.
Good: "New write retried 5 times; failures land in `dual_write_failures`; alert pages on any row older than 5 min."
Bad: dual write with errors swallowed.

## 5. Verify with counts and checksums
Trigger: the backfill or dual write reports done.
Do: compare row counts and a checksum per partition against the numbers written in the plan. The expected difference is zero, or a listed number with a reason.
Good: old and new both return 2,104,331,009 rows; daily checksum diff is zero for 30 days.
Bad: "Looks right on the dashboard."

## 6. Shadow reads before reads move
Trigger: a new read path exists and is not yet serving users.
Do: run the new read beside the old one on a sample, compare the results, log mismatches, and serve the old answer.
Good: "Shadow 5% of `GET /orders`; mismatch rate must stay under 0.1% for 48 h."
Bad: switching reads without a comparison.

## 7. Ramp with a feature flag
Trigger: reads or writes are switched to the new path.
Do: key a flag by percentage or tenant. Ramp in steps with a hold and a metric gate at each step.
Good: "`ORDERS_READ_NEW`: 1% for 2 h, 10% for 24 h, 50% for 24 h, then 100%."
Bad: a switch that moves every user at once.

## 8. Write the rollback for every phase
Trigger: any phase is planned.
Do: name the exact action, how long it takes, and what data is at risk if it runs.
Good: "Phase 5 rollback: set `ORDERS_READ_NEW` to 0%; under 1 minute; no data lost."
Bad: "Rollback: revert the change."

## 9. Mark the point of no return once
Trigger: a phase removes the old source of truth or drops data.
Do: write one line: `Point of no return: phase N`, the condition to pass, and the approver.
Good: "Point of no return: phase 7. Passes after 7 days of clean shadow reads; approved by Orders lead and Data lead."
Bad: a drop hidden in step 4 of a phase with no marker.

## 10. Restore a snapshot before any destructive step
Trigger: a DROP, TRUNCATE or large DELETE is in the plan.
Do: take a snapshot, restore it to a scratch instance, and record the restore time and the row count that matched.
Good: "Snapshot restored to scratch in 46 min; row count matched the source."
Bad: "We have backups."

## 11. Write the verification queries before the run
Trigger: the plan is being written.
Do: write each query with the expected number next to it, so the run can pass or fail.
Good: `SELECT count(*) FROM orders WHERE amount_minor IS NULL;` expected 0.
Bad: "Check the data is correct."

## 12. Limit the blast of each phase
Trigger: a phase touches every tenant or every region.
Do: move by cohort, starting with internal or low-value tenants, and widen only after the gate passes.
Good: "Cohort 1: internal accounts, 0.1% of rows, 3 days before cohort 2."
Bad: all tenants in phase one.

## 13. Tell people before they feel the change
Trigger: a user, partner or job sees the change, or downtime is possible.
Do: write each notice with the audience, the channel, the time relative to the change and the owner of the message.
Good: "T-7 days: partner notice by email; T-1: support macro; T0: status page entry."
Bad: "We will announce when it is done."

## 14. Gate each phase on named metrics
Trigger: the plan moves from one phase to the next.
Do: list the metrics, their thresholds and the window before the run starts. Record the go or no-go decision with the numbers.
Good: "Go for 10%: error rate within 0.2% of baseline; p95 within 10%; mismatch under 0.1% for 2 h."
Bad: "Looks good, go ahead."

## When not to act
- The change is a code refactor with no data movement. Use engineer-mind instead.
- The volume is unknown and cannot be measured. Measure it first and return to the plan.
- A destructive step has no tested restore and no named approver. Stop and ask.
- The owner of a reader or writer cannot be named. The reader is a blocker; list it as one.

## What to return
- The migration plan path, with the checker score and each WARN kept, one sentence each.
- The point of no return phase number and its approver.
- The phase-by-phase rollback time, so the on-call person knows the longest way back.
- The open questions that block a phase, each with the phase number.

## References
- `references/phase-patterns.md`: expand and contract, dual write versus backfill, shadow reads and the flag ramp, with the phase text to copy.
- `references/verification-queries.md`: count, checksum, sample diff and reconciliation queries, each with what the expected result means.
- `references/rollback-and-comms.md`: the rollback matrix, the point of no return rules and comms templates.
- `scripts/check_migration_plan.py`: validates a migration plan markdown file. Run with `python -I`.
