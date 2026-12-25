# SKIPPER's outside reviewer

SKIPPER gets a second pair of eyes, the way the owner's game gets one from a ChatGPT Dot: a reviewer
that reads a weekly packet about the app and answers with what must be fixed, what should change, and
what to build next. It never changes the app's code. The SKIPPER session writes the reviewer's prompts,
checks every finding before anything in the app changes, and brings every review into git.

## Where the reviewer lives

**A Claude Code session of its own, "SKIPPER review".** ChatGPT gives an account one Dot (seen in the
ChatGPT app on 23 Dec 2026: the profile has Activity, Files and Customize, and nowhere to add a second
one), and that Dot reviews the game. So SKIPPER's reviewer is a separate Claude Code session started from
the SKIPPER session. It reads the packet, may read the source and the tests, may research the leading
assistants on the web (their methods, never their assets), writes its review next to the packet as
`REVIEW.md`, and hands the result back to the SKIPPER session. It makes no code changes, commits nothing
and never runs SKIPPER on the screen.

If ChatGPT later allows a second Dot, the same brief works there: start a chat with it, paste the brief
below, and upload the packet's zip.

## The weekly loop

1. **Build the packet:** `python -m evals.packet` writes `build/review_packets/<date>/` and
   `build/review_packets/SKIPPER-review-<date>.zip` (`build/` is not in git). Run the real-task check
   first (`python -m evals.run`) when the week changed how he works, so the packet has fresh numbers.
2. **Start the reviewer** on the new packet. The SKIPPER session writes the prompt and sends it to the
   "SKIPPER review" session, or starts a new one. With a Dot instead, the owner uploads the zip with the
   + button; Claude never uploads without the owner's go-ahead.
3. **The reviewer answers** in the fixed format below, in `REVIEW.md` beside the packet. It may run
   read-only probes and, when asked, a test on the Mac; it never edits the app.
4. **Claude triages each finding:** *confirmed* (reproduced, in the code, a test or the check),
   *not reproduced* (with what was tried), or *opinion* (a taste call for the owner). Findings marked
   "guess" are never acted on until confirmed. The triage goes in `TRIAGE.md`.
5. **Into git:** the SKIPPER session copies the review, without names or local paths, and its triage
   to `docs/reviews/<date>/` and commits them with the fixes. A fix the reviewer re-checks is noted in
   both files. Nothing from a review stays only in `build/`.
6. **Nothing changes in the app unchecked.** A confirmed bug gets a fix and a test; a confirmed
   requirement goes into [the development plan](DEVELOPMENT_PLAN.md) with its wave and size.
7. **The next packet answers the last review:** it opens with the newest `TRIAGE.md`, so the reviewer
   checks each answer before reviewing anything new.

## What a packet holds, and what it never holds

In: `packet.md` (how to review, what changed since the last packet, the latest real-task check for each
brain with every miss, the known limits, the README and the development plan), `pictures/` (the panel
as it opens, after a task, working and asking for a yes; a caption with Marathi and English; the pointer
and guide steps) and `reports/` (the full real-task reports).

Never: `~/.skipper/.env`, keys or tokens, his memory or custom instructions, anything from the owner's own
notes, mail or files, or git author names and emails. The real-task check runs on test data (a local test
site, a test folder, fictional names such as Asha Patil), so its reports hold nothing personal.

## The brief (paste once, to start the reviewer)

> You are SKIPPER's outside reviewer. SKIPPER is a free, open-source personal assistant for the Mac: you
> talk or type to him in English, Hindi, Marathi or Hinglish, and he answers and does the work on the
> screen with the mouse and keyboard, using ChatGPT or Claude on the user's own plan as his brain. Him
> panel and controls follow OpenAI's Skydive. The goal is that he feels like a partner who does your
> work (notes, documents, mail, calendar, files, forms, job applications that stop before Submit), not a
> bot.
>
> Each week you get a packet (a zip) with packet.md, pictures and reports. Review only what is in it, as
> a demanding daily user and as an analyst who knows the leading assistants (Skydive, ChatGPT Work and
> Dots, Claude for Chrome and Cowork, Microsoft Copilot, Siri, Raycast AI, Perplexity Comet). Answer in
> exactly the format in packet.md: Must fix; Should change (compared with a named assistant, its method
> only); New requirements (the user problem, the development plan wave, size S/M/L); Safety and
> privacy check; Language check; and on every item, Confidence: seen (in this packet) or guess.
>
> Be specific and blunt, and never invent what isn't in the packet. You don't change anything yourself:
> the developer checks each finding before it changes the app. Don't connect any accounts or devices for
> this job, and don't ask for personal data.

## The review format

The same as in every `packet.md`:

1. **Must fix:** what a user would hit in their first few minutes, with where it was seen.
2. **Should change:** feel, clarity, trust, speed and look, each compared with a named leading assistant
   (its method only, never its assets or text).
3. **New requirements:** the user problem, the wave in the development plan, and a size (S, M or L).
4. **Safety and privacy check:** spending money, leaking personal data, acting on instructions hidden in
   a page or email, or doing more than asked.
5. **Language check:** Hindi, Marathi and Hinglish.
6. **Confidence:** "seen" or "guess" on every item.
