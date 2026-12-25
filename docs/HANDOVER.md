# SKIPPER: handover

The current state on one page. Update it at the end of every piece of work: replace what is out of date
instead of adding to it. History belongs in git, plans in `DEVELOPMENT_PLAN.md`.

**Last updated:** 25 Dec 2026

## Current state

- Version 0.15.0. `main` on GitHub has everything up to pull request #4.
- Pull request #6 (`feature/patient-voice`) has help at the right moment (plan #16), the project setup for Claude
  and the patient voice (plan #14). It replaces #5, which is closed.
- `claude/project-thread-4rgit0` is that branch plus the first slice of job applications (plan #22, draft pull request #7)
  and Sarvam for Hindi and Marathi (plan #19), the Activity view (plan #11), and then a PDF
  résumé and the biodata (plan #22).
- The local `main` branch is behind GitHub's: update it before starting a new branch from it.

## Open

- Tested with stand-ins only: the suggestion card, waiting through pauses, short spoken replies, and filling in a
  real job form. Try them before merging.
- Pull request #7 was checked on the Mac (local branch `claude/pr7-mac-check-2ef7f1`, from `ce682ab`, not pushed).
  **The full test suite has not been run there yet:** a game test was using the Mac. Lint passes, and so do
  test_safety, test_jobs, test_activity, test_sarvam and test_ears. Run the full suite before merging.
- Fixed on that branch: a request about a position in shares counted as a job application (it got your details, and
  Confirm was no longer held back); Return or Space could submit a job form; a password or code stayed in the
  journal's words; Sarvam's ears stayed open until the task ended after switching back; the list of where you've
  applied went to the brain with the next request.
- The Mac's PDF reader (PDFKit) read made-up résumés well: two pages, two columns, locked, scanned and damaged ones.
- In Private mode the journal still has the words of the steps (a saved note's text), because Undo needs them.
- Sarvam (`--stt sarvam`, `--tts sarvam`): tested with a stand-in for its service, never with a real key or voice.
  Offline Indian-language models need installs, so they wait for the owner's OK.
- The Activity window was drawn with the Mac's AppKit and made-up data, off screen, and its layout is fine in light
  mode. Not tried: dark mode, and the window open in the running app.
- Plan #16's second half, background work that prepares things, is not built.
- The app installed on the owner's Mac is still FRIDAY 0.14.0. Moving to 0.15 is the owner's decision;
  the steps are in the README under "Upgrading from FRIDAY".
- Much of 0.15 has not been tried on a real screen: see "Limits" in the README. The real-task check has not
  been run on it.

## Next

1. Try the features above on the Mac, then merge pull request #6, and job applications after it.
2. Install 0.15 and run the real-task check while the Mac is free.
3. Take the next item from `DEVELOPMENT_PLAN.md`.
