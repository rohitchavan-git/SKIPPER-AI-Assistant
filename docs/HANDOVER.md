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
- Job applications: a PDF résumé was read with pdftotext on Linux; the Mac's own reader (PDFKit) has only run with
  a stand-in. Try `skipper jobs resume` with a real PDF.
- Sarvam (`--stt sarvam`, `--tts sarvam`): tested with a stand-in for its service, never with a real key or voice.
  Offline Indian-language models need installs, so they wait for the owner's OK.
- The Activity window has only been drawn with a stand-in for AppKit: look at its layout on the Mac.
- Plan #16's second half, background work that prepares things, is not built.
- The app installed on the owner's Mac is still FRIDAY 0.14.0. Moving to 0.15 is the owner's decision;
  the steps are in the README under "Upgrading from FRIDAY".
- Much of 0.15 has not been tried on a real screen: see "Limits" in the README. The real-task check has not
  been run on it.

## Next

1. Try the features above on the Mac, then merge pull request #6, and job applications after it.
2. Install 0.15 and run the real-task check while the Mac is free.
3. Take the next item from `DEVELOPMENT_PLAN.md`.
