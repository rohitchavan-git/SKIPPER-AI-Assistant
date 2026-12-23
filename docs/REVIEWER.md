# FRIDAY's outside reviewer

FRIDAY gets a second pair of eyes, the way Rohit's game gets one from the Shikra Review Dot: a reviewer
that reads a weekly packet about the app and answers with what must be fixed, what should change, and
what to build next. It never changes the code or uses the Mac. Claude checks every finding before
anything in the app changes.

## Where the reviewer lives

**A Claude Code session of its own, "FRIDAY review".** ChatGPT gives an account one Dot (seen in the
ChatGPT app on 23 Dec 2026: the profile has Activity, Files and Customize, and nowhere to add a second
one), and that Dot reviews the game. So FRIDAY's reviewer is a separate Claude Code session started from
the FRIDAY session. It reads the packet, may read the source and the tests, may research the leading
assistants on the web (their methods, never their assets), writes its review next to the packet as
`REVIEW.md`, and hands the result back to the FRIDAY session. It makes no code changes, commits nothing
and never runs FRIDAY on the screen.

If ChatGPT later allows a second Dot, the same brief works there: start a chat with it, paste the brief
below, and upload the packet's zip.

## The weekly loop

1. **Build the packet:** `python -m evals.packet` writes `build/review_packets/<date>/` and
   `build/review_packets/FRIDAY-review-<date>.zip` (`build/` is not in git). Run the real-task check
   first (`python -m evals.run`) when the week changed how she works, so the packet has fresh numbers.
2. **Start the reviewer** on the new packet: a new "FRIDAY review" session from the FRIDAY session (or,
   with a Dot, Rohit uploads the zip with the + button; Claude never uploads without his go-ahead).
3. **The reviewer answers** in the fixed format below, in `REVIEW.md` beside the packet.
4. **Claude triages each finding:** *confirmed* (reproduced, in the code, a test or the check),
   *not reproduced* (with what was tried), or *opinion* (a taste call for Rohit). Findings marked
   "guess" are never acted on until confirmed.
5. **Nothing changes in the app unchecked.** A confirmed bug gets a fix and a test; a confirmed
   requirement goes into [the development plan](DEVELOPMENT_PLAN.md) with its wave and size.
6. **The next packet answers the last review:** its "What changed" section lists what was fixed,
   planned or declined, so the reviewer can check.

## What a packet holds, and what it never holds

In: `packet.md` (how to review, what changed since the last packet, the latest real-task check for each
brain with every miss, the known limits, the README and the development plan), `pictures/` (the panel
as it opens, after a task, working and asking for a yes; a caption with Marathi and English; the pointer
and guide steps) and `reports/` (the full real-task reports).

Never: `~/.friday/.env`, keys or tokens, her memory or custom instructions, anything from Rohit's own
notes, mail or files, or git author names and emails. The real-task check runs on test data (a local test
site, a test folder, fictional names such as Asha Patil), so its reports hold nothing personal.

## The brief (paste once, to start the reviewer)

> You are FRIDAY's outside reviewer. FRIDAY is a free, open-source personal assistant for the Mac: you
> talk or type to her in English, Hindi, Marathi or Hinglish, and she answers and does the work on the
> screen with the mouse and keyboard, using ChatGPT or Claude on the user's own plan as her brain. Her
> panel and controls follow OpenAI's Skydive. The goal is that she feels like a partner who does your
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
