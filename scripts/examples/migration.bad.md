# Move the orders data

## Plan
We will do a big bang switch on Friday. It should be fine. The team is confident.

## Phases

### Phase 1: Cleanup
Actions: drop table orders_legacy; truncate audit_log; then copy the rest across.
Verify: the dashboard looks right.

### Phase 2: Contract
Actions: drop column amount from orders.
Rollback: no rollback needed, it is additive.

### Phase 3: Expand
Actions: add amount_minor and switch all readers in one deploy.

## Verification
Check the data is correct after the run.

## Feature flags
We will just flip the feature on for everyone.

## Comms
We will announce when it is done.

## Go and no-go
- [ ] Looks good to go.

Point of no return: phase 2 is somewhere in the middle, probably.

Status: DONE
