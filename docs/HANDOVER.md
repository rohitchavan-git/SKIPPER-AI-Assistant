# SKIPPER: handover

The current state on one page. Update it at the end of every piece of work: replace what is out of date
instead of adding to it. History belongs in git, plans in `DEVELOPMENT_PLAN.md`.

**Last updated:** 25 Dec 2026

## Current state

- Version 0.15.0. `main` on GitHub has everything up to pull request #4.
- `feature/claude-bridge` is ahead of it, with no pull request yet: help at the right moment (plan #16), the
  suggestion card shown when a task ends, and the project setup for Claude (`CLAUDE.md`, this file).
- `feature/patient-voice` is that branch plus the patient voice (plan #14), which was written separately in
  pull request #5. The two are combined and tested together here, so this branch replaces #5.
- The local `main` branch is behind GitHub's: update it before starting a new branch from it.

## Open

- The suggestion card is tested with stand-ins only: try it on a real screen before merging.
- The patient voice has not been tried with a real microphone or voice.
- Plan #16's second half, background work that prepares things, is not built.
- The app installed on the owner's Mac is still FRIDAY 0.14.0. Moving to 0.15 is the owner's decision;
  the steps are in the README under "Upgrading from FRIDAY".
- Much of 0.15 has not been tried on a real screen: see "Limits" in the README. The real-task check has not
  been run on it.

## Next

1. Try the suggestion card and the patient voice, open a pull request for `feature/patient-voice`, and close #5.
2. Install 0.15 and run the real-task check while the Mac is free.
3. Take the next item from `DEVELOPMENT_PLAN.md`.
