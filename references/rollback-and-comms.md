# Rollback, point of no return and comms

## The rollback matrix
One row per phase. The checker looks for a row or bullet for every phase and a time to roll back. Fill every column.

| Phase | Rollback action | Time to roll back | Data at risk | Tested |
|---|---|---|---|---|
| 1 Expand | revert the reader deploy | under 15 min | none | staging, date |
| 2 Dual write | flag off for the writer | under 5 min | none while the old write runs | staging, date |
| 3 Backfill | stop the job; clear the new column in batches | about 6 h | none; the column is derived | staging with 1% of rows, date |
| 4 Verify | shadow reads off | under 1 min | none | date |
| 5 Read cutover | flag to 0% | under 1 min | none | date |
| 6 Write cutover | re-enable the old write | under 5 min | rows written in the gap, rebuilt from the new column | date |
| 7 Contract | restore snapshot to a new instance | about 60 min | rows written after the snapshot, listed | date |

Rules for a good rollback:
- The action is a named switch, command or script, not a description.
- The time is measured, not guessed. Record the drill date and the time it took.
- The data at risk is stated even when the answer is none.
- If the rollback depends on something else running, name that dependency.

## Point of no return
The point of no return is the last phase where the plan can still return to the old state without a restore. Mark it once, with a single line:

```
Point of no return: phase 7. <condition to pass>. Approved by <role>, <role>.
```

Where to put it:
- At the phase that drops the old source of truth, or stops the last old write path.
- Not before verification has passed. Verification must happen while the way back is cheap.
- Not after contract. Everything after the marker must be reversible without a restore.

What must be true before the marker is crossed:
- The rollback rows above are drilled, not only written.
- The snapshot is restored to a scratch instance, and the count matched.
- The approver is named and has read the verification results.
- The comms for the step have gone out.

Once crossed, say so in the run log with the time. The next phase is not reversible by flag.

## Comms plan

Comms is a schedule, not a single announcement. Each notice has five fields: audience, channel, time, message, owner.

| Time | Audience | Channel | Message | Owner |
|---|---|---|---|---|
| T-14 days | internal consumers (Billing, Reporting, Support) | team channel and email | what changes, the dates, the phases | Orders lead |
| T-7 days | external partners on the API | email from the partner manager | field deprecation date and new field name | Partner manager |
| T-1 day | support staff | support macro | what customers may see and what to say | Support lead |
| T0 | status page readers | status page | the window, the impact, the next update time | Comms lead |
| T+1 hour | internal consumers | channel post | first results and any mismatch | Orders lead |
| Before point of no return | approver and leads | direct message and ticket | the verification numbers and the go decision | Data lead |

Rules:
- Write the notice before the change, so the words are reviewed when nobody is under pressure.
- Name the next update time in every notice during the change window.
- Tell users what they will see and what they will not see. "No change at the API" is a useful sentence.
- After the change, post the result with the numbers from the verification queries.

## Go and no-go gates
Each gate is a checkbox with a metric, a threshold and a window:

```
- [ ] Phase 5: error rate within 0.2% of baseline at each ramp step. Threshold: 0.2%.
```

A gate that cannot be measured is a gate that will be argued about later. Replace "looks good" with a number before the phase starts.
