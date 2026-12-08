# Contributing

## Changing a check
1. Edit the check in `scripts/check_migration_plan.py`. Each check gives one status per item: OK, WARN or FAIL.
2. Update the matching rule in `SKILL.md` and the phase text in `references/phase-patterns.md`.
3. Run the checker on both samples. The good sample must still score 90 or more, and the bad sample must still show FAIL lines.

## Adding a red-flag phrase
Phrases are in `RED_FLAGS_FAIL` and `RED_FLAGS_WARN` at the top of the checker. Use lower case. Add the same phrase to the red flags list in `SKILL.md`.

## Testing
```sh
python -I scripts/check_migration_plan.py scripts/examples/migration.sample.md
python -I scripts/check_migration_plan.py scripts/examples/migration.bad.md
```

## Style
Plain words. No em or en dashes in skill text, examples or checker messages. Examples are invented and name no company, person or real system.
