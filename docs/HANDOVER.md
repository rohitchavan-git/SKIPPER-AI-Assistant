# SKIPPER: handover

The current state on one page. Update it at the end of every piece of work: replace what is out of date
instead of adding to it. History belongs in git, plans in `DEVELOPMENT_PLAN.md`.

**Last updated:** 26 Dec 2026

## Current state

- Version 0.15.0. `main` on GitHub has everything up to pull request #8: help at the right moment (plan #16), the
  project setup for Claude, the patient voice (plan #14), the first slice of job applications (plan #22), Sarvam for Hindi and Marathi (plan #19), the Activity view (plan #11), a PDF
  résumé and the biodata (plan #22), and then the rest of the plan that needs no install and no real Mac: work in the
  background (#16), modes, About you and a writing style (#24), memory per project and past tasks (#12), many renames and
  ordinary forms (#15), the applied list that keeps itself (#22) and a second slice of the router (#4).
- Pull request #8 added the rest of Q17: numbered badges (`screen/choices.py`) and circling with
  the pointer (`circle.py`), and `play` (`youtube.py`): "play ... on YouTube" opens the first video. Reading YouTube's
  page was tested with a made-up page only: try it on the Mac, with Safari's Auto-Play setting.
- Also there, after the owner's reports of 26 Dec 2026: SKIPPER.app never listened for the wake word while idle (only
  `skipper listen` in Terminal did); now it can (`app/wake_watch.py`, off by default). A loud room no longer keeps him
  listening for 25 s: checked on the Mac with synthetic voices, but the longer pause in a loud room only on Linux.
- "Doesn't hear me, can't click" (owner, 26 Dec 2026): two tries at the microphone ended without a request and nothing in
  the log said why. Now app.log and the panel say why, quieter speech counts, new earphones are found, macOS's question is waited for,
  and the panel's buttons take the first click. None of it tried on the Mac; the cause there isn't known.
- `claude/siri-panel` is `main` plus the owner's wish of 26 Dec 2026 to look, answer and be set up like Siri: dark glass and
  an orb (`app/orb.py` has its movements, `app/ui.py` draws it), Settings > Responses and Voice, settings in parts, Delete
  history. The default changed: a spoken request is answered aloud. Written on Linux: the drawing, the glass and the
  voices have never run on a Mac, and `tests/test_look.py` is skipped on Linux. Look there first.
- The local `main` branch is behind GitHub's: update it before starting a new branch from it.

## Open

- Tested on Linux with stand-ins only, not run on the Mac yet: everything named last above, and Q17's badges and circling. Look first at the new windows
  (About you, the prepared text with Copy and Close) and at the card's Show button.
- Tested with stand-ins only: the suggestion card, waiting through pauses, short spoken replies, and filling in a
  real job form.
- Pull request #7, up to `eca4973`, was checked on the Mac and the fixes are in it.
  The full test suite passes there (1,658 tests; one is skipped, since it is only for computers without AppKit), and
  so does lint.
- Fixed in that check: a request about a position in shares counted as a job application (it got your details, and
  Confirm was no longer held back); Return or Space could submit a job form; a password or code stayed in the
  journal's words; Sarvam's ears stayed open until the task ended after switching back; the list of where you've
  applied went to the brain with the next request.
- Fixed in a second check, on Linux and not yet tried on the Mac: a timer vanished from Activity (and from Undo) after
  a setting changed; "show me your activity" while he worked stopped the task; a spoken yes through Sarvam got no
  answer, and now he says to use the button.
- The Mac's PDF reader (PDFKit) read made-up résumés well: two pages, two columns, locked, scanned and damaged ones.
- In Private mode the journal still has the words of the steps (a saved note's text), because Undo needs them.
- Sarvam (`--stt sarvam`, `--tts sarvam`): tested with a stand-in for its service, never with a real key or voice.
  Offline Indian-language models need installs, so they wait for the owner's OK.
- The Activity window was drawn with the Mac's AppKit and made-up data, off screen, and its layout is fine in light
  mode. Not tried: dark mode, and the window open in the running app.
- SKIPPER 0.15.0 was installed on the owner's Mac on 25 Dec 2026 from `main` (without #6 and #7), and moved `~/.friday` to
  `~/.skipper`.
- Much of 0.15 has not been tried on a real screen: see "Limits" in the README. The real-task check has not
  been run on it.

## Next

1. Reinstall from `main`, and try the patient voice, the suggestion card and #7's features. Then the badges and circling.
2. Run the real-task check on 0.15 while the Mac is free.
3. What's left in `DEVELOPMENT_PLAN.md` needs the owner: installs (EventKit, Vision for numbers inside pictures, ScreenCaptureKit
   for Q20, offline voices for #19), a real Mac (Q1, Q19's measurement, #27), money (Q21, $99 a year)
   or a decision (#1's spoken yes, #28, #30).
