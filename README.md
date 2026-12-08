<p align="center"><img src="assets/logo.png" width="88" alt="migration-plan logo"></p>
<h1 align="center">migration-plan</h1>
<p align="center">Plans a migration in phases: dual write, backfill, verification counts, flag cutover, rollback at each step.</p>
<p align="center"><a href="https://github.com/mrigankad/migration-plan/releases"><img src="https://img.shields.io/github/v/release/mrigankad/migration-plan?color=111111&label=release" alt="release"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT"></a> <img src="https://img.shields.io/badge/python-3.8%2B-111111?logo=python&logoColor=white" alt="python"> <img src="https://img.shields.io/badge/Claude%20Code-skill-111111?logo=anthropic&logoColor=white" alt="Claude Code skill"></p>
<p align="center"><img src="assets/hero.png" alt="migration-plan"></p>
## What it does
Plans a system or data migration the way a careful platform engineer does: expand before contract, dual write with reconciliation, batched backfill, count and checksum verification, shadow reads, a feature flag ramp, a rollback for every phase and a marked point of no return. Use it when a table, store, service, schema or API is being replaced, or when data must move to a new shape or location without downtime. Trigger phrases: "migration plan", "expand and contract", "backfill plan", "dual write", "cutover plan", "shadow reads", "point of no return", "how do we move this table". Ships scripts/check_migration_plan.py, which validates a migration plan markdown for phase order, rollback per phase, verification counts, flag ramp, the point of no return, destructive steps, comms and go/no-go gates.

## How it works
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

## Install
```sh
git clone https://github.com/mrigankad/migration-plan ~/.claude/skills/migration-plan
```
Restart Claude Code, then ask for it by name or run `/migration-plan`.

## Check the output
Every run ends with a checker pass. You can also run it yourself, no dependencies:
```sh
python scripts/check_migration_plan.py scripts/examples/migration.bad.md
```

## The rules (14)
| # | Rule |
|---|---|
| 1 | Scope the migration with numbers |
| 2 | Expand before you contract |
| 3 | Backfill in batches with a checkpoint |
| 4 | Dual write only with a failure record |
| 5 | Verify with counts and checksums |
| 6 | Shadow reads before reads move |
| 7 | Ramp with a feature flag |
| 8 | Write the rollback for every phase |
| 9 | Mark the point of no return once |
| 10 | Restore a snapshot before any destructive step |
| 11 | Write the verification queries before the run |
| 12 | Limit the blast of each phase |
| 13 | Tell people before they feel the change |
| 14 | Gate each phase on named metrics |

Full rules with examples are in [SKILL.md](SKILL.md).

## Repo layout
| Path | What |
|---|---|
| `SKILL.md` | the skill Claude loads |
| `references/phase-patterns.md` | phase patterns |
| `references/rollback-and-comms.md` | rollback and comms |
| `references/verification-queries.md` | verification queries |
| `scripts/check_migration_plan.py` | output checker |

## Part of a set
One of a family of Claude Code skills that ship with a checker and a designed README. See also [humanize](https://github.com/mrigankad/humanize).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
