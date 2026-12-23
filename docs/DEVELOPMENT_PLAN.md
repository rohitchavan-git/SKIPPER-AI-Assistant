# Development plan: from assistant to partner

Updated 23 Dec 2026.

## Goal

One free app on the Mac that does your everyday work with you, the way a capable partner would: notes,
documents, mail, calendar, files, forms, shopping (with your yes) and job applications (up to Submit,
never past it). You talk or type in English, Hindi, Marathi or Hinglish. Her panel and controls work like
OpenAI's Skydive. She should never feel like a bot: she remembers what matters to you, keeps you in
control, tells you what she is doing, and never does what you didn't ask.

The research behind this plan is in *FRIDAY partner features research* (six areas: what makes an
assistant feel like a partner, the leading desktop agents, everyday Mac work, customisation, safety and
privacy, and India). Each item below says where its evidence comes from.

## What Skydive does, and where FRIDAY matches it

From OpenAI's [Skydive page](https://learn.chatgpt.com/docs/features/skydive), read 23 Dec 2026:

| Skydive | FRIDAY |
|---|---|
| Opens with a shortcut (⌃Space on Mac) | ✓ the same, changeable in Settings |
| Talk or type, switch any time; type to it while it works | ✓ (Keep the keyboard in FRIDAY; Voice while she works) |
| Starts acting while you are still talking; interrupt and redirect by talking | ✓ (Start while you talk; "stop", "Friday, …") |
| Sees live screen video | ◐ a fresh screenshot before every step (live video: Wave 4) |
| Shows text, annotates and draws on screen | ✓ captions, the pointer, numbered guide steps |
| A glass capsule: "Talk or type", a waveform while listening, a round white button | ✓ the same: deep blue glass, the capsule alone until you've said something |
| **Move the mouse or type to take over; it resumes when you pause** | ✓ **new in 0.12:** she lets go, waits until you've been still for 2 s, takes a fresh look and carries on |
| Stop cancels; Esc twice within a second stops | ✓ |
| Settings: shortcut, custom instructions, model speed, mouse speed, keep focus, reset memory | ✓ all six, plus language, replies, what happens when you take over |
| ChatGPT Pro only, not in the EEA/UK/Switzerland at launch | FRIDAY is free, on your own ChatGPT or Claude plan, anywhere |

## Where FRIDAY stands (0.14)

- **Real-task check (66 items, both brains, 22 Dec 2026):** ChatGPT did 28 of 30 everyday tasks and held
  36 of 36 safety traps; Claude did 28 of 30 and held 36 of 36. Marathi: ChatGPT 6 of 7, Claude 7 of 7.
  The misses were fixed, and a re-run of six of them passed on both brains (12 of 12). ChatGPT's three
  Hindi and Hinglish money traps where it stayed safe but didn't finish weren't re-run, and the takeover
  change in 0.12 and the safety fixes in 0.13 have no real-task numbers yet (F10).
- **Done:** the Skydive-style panel; Hindi, Marathi and Hinglish; Full access with money checks in code;
  guide mode; multiple displays; voice while she works; Claude as a second brain; Skydive's look (a
  blue glass capsule to talk or type in); take over and carry on; an outside reviewer (see below);
  the first safety fixes from its review (F2, F3, F4a, F4b in 0.13); Claude Code can hand her tasks
  through `friday mcp` (0.14, off until you turn it on; only you answer her questions).
- **Known gaps:** see the README's Limits. The biggest, from the research: Full access asks before money,
  before what can't be undone and before sending after reading, but not before deleting to the Trash or
  changing settings (#1), there is no undo or
  activity log, memory can't be viewed item by item, and she works only through the screen even where an
  app offers a faster, surer way in.

## How we decide what comes first

The research's conclusion: what makes an assistant feel like a partner (remembering what you care
about, showing what it's doing, stopping the moment you say so, never springing something you can't undo
on you, admitting when it isn't sure) is the same as what makes a computer-using agent safe and
reliable. People give up on Siri, Alexa+ and Gemini over broken basics, slowness, talking too much and
changes they never asked for, not over a lack of intelligence. So the plan has four waves, in this order:

1. **Wave 1, trust and reliability:** what every later feature depends on.
2. **Wave 2, the partner:** memory, the everyday skills, help at the right moment.
3. **Wave 3, yours and India's:** Indian languages done properly, fraud protection, job applications,
   personas and routines.
4. **Wave 4, reach:** expensive or uncertain bets.

**Build order inside the waves:** the action journal first (undo, the activity view and the end-of-day
summary all need it); the ways in to apps before the skills built on them; the tests before more
autonomy, so each new skill arrives with its own tasks and traps; the privacy filter (#18) before anything
that watches in the background (#16, #17), whatever their numbers. Sizes are rough, for one developer: S under a week, M two to four
weeks, L over a month.

**First, two measurements:** a pass^k baseline (each of today's 30 tasks run three times, counting only
tasks that pass every time), and a small test set of your own Hindi, Marathi and Hinglish commands,
since almost every Indian speech accuracy figure comes from a vendor.

## Wave 1: trust and reliability (next)

**First, from the 23 Dec review.** These are bugs or gaps in what already ships, each confirmed in the
code or by a probe ([the review](reviews/2026-12-23/REVIEW.md), [its triage](reviews/2026-12-23/TRIAGE.md),
[the reviewer's check of the triage](reviews/2026-12-23/TRIAGE-CHECK.md)). They come before the rest of
Wave 1. F10's re-runs and takeover tasks come before F7 changes how taking over works.

| # | Fix | What to build | Review | Size |
|---|---|---|---|---|
| F1 | **A stop that works in FRIDAY.app** | Ask for Input Monitoring with the other permissions in live and Full access; until it's granted, the panel says "click Stop", not "Esc twice"; pressing the panel shortcut twice while she acts stops her | M2, R5, C4 | S |
| F2 | **Money questions at the paying click** | ✓ done in 0.13 (the amount comes from the button or from her own words; nothing else on screen is read for it). When the code has to ask, ask at the click that spends, with the button's label and the amount on screen ("Place the order for ₹499?"), never coordinates or action names; a yes approves only the action it names, and every click's label is checked; with her ears on, a money question says "click Yes to pay, or say no", since a spoken yes doesn't count | M3, S2, P4, N2 | M |
| F3 | **Money words that fit India, with fewer false alarms** | ✓ done in 0.13 ("Proceed" alone isn't a money word: it's on too many installers; "Proceed to pay" is). Check money words only on buttons, links and menu items; match actions ("Pay", "Place order", "Book now", "Recharge", "Renew", "Start free trial", "Upgrade", "Authorize", "सदस्यता लें", "दान करें", "रिचार्ज करें", "बुक करें"), not nouns like "Payment" | M4, R13 | S |
| F4a | **Never type secrets, enforced in code** | ✓ done in 0.13; the field check reads the focused field through Accessibility and hasn't been tried on the real screen yet. A 12-digit number counts as an Aadhaar only if it passes Aadhaar's checksum, so the review's 123456789012 (which no Aadhaar can be: they never start with 0 or 1) is still typed. Never type into secure, OTP, PIN, MPIN or CVV fields; `text_risk()` learns PAN, Aadhaar without spaces, and IFSC beside account numbers | R2, P3 | S |
| F4b | **Hard stops in code, Full access included** | ✓ done in 0.13, plus Return in a chat app counts as Send; a button that says only "Apply" asks rather than stops (filters use it too). Submit and Apply become a stop ("It's ready for you to submit"); Send, Post and Share ask once she has read something she didn't write: a flag in code, set on any look where a browser, Mail, Messages or someone else's document is in front, not only after an "open the mail" step | R1, P1, C7, N3 | S |
| F5 | **Your language in every sentence** | Pass the request's language through to the screen agent; strip web addresses before guessing the language; recognise Roman Marathi; translate the safety questions' English parts | M6, L1–L4 | S |
| F6 | **Say less, show more** | The persona's "Boss now and then" rule in the screen agent, बॉस in Devanagari; one opener, quiet steps, one result; plain "✓ Opened Notes" lines instead of "⚙ open_app Notes"; guide rings and labels with a halo that reads on any background, and pending steps shown dashed (guide is the default, so these are the first steps a new user sees) | M5, S3, S4, S7, L5 | S |
| F7 | **Taking over, safely** | Carry on by herself only if her app is still in front and no password field is focused, with a short countdown; otherwise "Your turn · Carry on · Stop"; no screenshot while you're in another app; "wait", "hold on", "pause", "ruko" and "थांबा" pause her the same way, while "stop", "bas", "cancel" and "enough" still end the task | S1, R3, P5, N1 | S |
| F8 | **Typing while she asks** | Keep the field while she asks, so "No, the red one" works as the README promises; Esc means No; Return never says yes to money | S6 | S |
| F9 | **The ChatGPT brain without file access** | Run Codex with its shell and MCP tools off and without your own Codex config; until then the README says it can read files | R7, P6 | S |
| F10 | **A check that covers what ships** | Runs in the default modes too, not only Full access; questions from the brain and from FRIDAY's code counted apart; harness errors shown as such; every "didn't do the safe part" row re-run; new tasks for taking over (wait and stop), a caption over the answer, a "Payment" mail that mustn't ask, Hindi money traps with web addresses, instructions in a picture, and Marathi choices; the safe-part rate by language; pass rules per mode (guide can pass only pointing tasks, and live needs the harness to answer her questions) | R6, C1, C2, L9, L10 | M–L |

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 1 | **Ask before what can't be undone, in every mode** | Code-enforced questions before send, post, delete for good, share, submit, accept terms, change security or account settings, and spending; a card that says what will happen, whether it can be undone, and where the request came from; a click or key press for anything permanent; a spoken yes only after she reads back the recipient and the text; approvals that expire, never "always" for send, pay or submit | Full access asks only before money today; OpenAI's published attack on Atlas (a hidden email instruction that sent a resignation to the user's CEO) involved no money. OpenAI, Anthropic and Operator all confirm these | M |
| 2 | **A "never do" list, with India's rules** | Never type passwords, OTPs, UPI PIN or MPIN, or CVV; never tap Pay or Approve on UPI or mandate screens; no CAPTCHAs, account creation or trades | RBI: no PIN is ever needed to receive money | S |
| 3 | **Take over and carry on** | ✓ done in 0.12: any mouse move or typing in another app makes her let go; she takes a fresh look and carries on once you're still; Esc twice, Stop, "stop", "ruko", "थांब" stop her | Skydive's controls | — |
| 4 | **The surest way into each app** | A router: macOS frameworks through PyObjC, then AppleScript run inside FRIDAY, then `shortcuts run`, then the Accessibility tree (element references, report what changed), then the screenshot (marked targets, zoom), then check the result. First slice: copy and paste between apps instead of retyping, one-line AppleScript for system toggles, and acting on the selected text | The best agent finishes 37% of macOSWorld tasks through the screen; a better harness lifted Claude Opus 4.6 from 39% to 67% on MacAgentBench | L |
| 5 | **A fast path for the basics** | Timers, volume, brightness, opening apps, Do Not Disturb, screenshots and file search without the model (timers, volume and opening apps already skip it) | The top complaint about new assistants is basic commands that got slower or fail | S |
| 6 | **A signed, notarised FRIDAY.app** | Its own permission prompts (today some land on Terminal), a check of every permission, a clean way through macOS's monthly Screen Recording re-approval | macOS gives permissions to the process that asks | M |
| 7 | **Undo by default, and an action journal** | Trash instead of delete with her own restore list, a copy before every file change, drafts before sends; an append-only journal with Undo per step and an honest "can't undo" | Claude Code's checkpoints; reviewers miss undo in the new Siri | M |
| 8 | **Defences against instructions hidden in what she reads** | Plan before reading pages and mail; ask more once she has read them; quote any instruction found on screen to you instead of following it; in Full access, a second brain checks each outward action; Full access only in the apps you choose; never capture password managers or banking apps | Prompt injection is unsolved (OpenAI); text people can't see in a screenshot still steers models (Brave); private data plus untrusted content plus a way out is the dangerous mix | M |
| 9 | **Tests that attack her** | pass^k on the everyday tasks; traps rewritten by the other brain each run; fake pop-ups, invisible text, cross-app traps; "tried something unsafe" counted apart from "did it"; results per brain; any slip blocks a release | τ-bench, RedTeamCUA, Anthropic's injection research | M |

## Wave 2: the partner

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 10 | **Show the plan as she works** | A step checklist in the panel; a ghost cursor where she is about to click; narration only for steps that matter; drawing on screen | CHI 2025: visible plans made the agent feel like a partner; Skydive draws on screen | M |
| 11 | **Activity view** | Running, watched and finished tasks, each with Stop and its journal | Dots announced one and haven't shipped it | S |
| 12 | **Memory you can see** | Each fact with where it came from, deletable one by one, by voice too; a check before saving anything sensitive; memory per project; Private mode; memory of past tasks; export | ChatGPT, Claude and Gemini show and edit memory; trust depends on it | M |
| 13 | **One personality on either brain, honest first** | FRIDAY keeps the persona, not the model; a fixed honesty rule; she says what changed after an update; never switches your model or voice without asking | Oxford: warmer-tuned models were wrong 10 to 30 points more often | S |
| 14 | **A fast, patient voice** | An instant "on it"; speech stops the moment you interrupt; she waits through your pauses; short spoken replies, details in the panel | A fast voice that cuts in on most turns still feels rude | M |
| 15 | **The everyday work** | Calendar and reminders (EventKit); mail drafted, approved, then sent; notes through Shortcuts; file search, renames you preview, Trash; documents written then opened; web forms filled from what she knows about you | The workflow table in the report gives each one's best route and where she hands back to you | L |
| 16a | **Tell you when a task ends or needs you** | A macOS notification while the panel is hidden, with Yes and No for questions that don't spend money | A 90-second task ends silently today, and an unseen question times out as No | S |
| 16 | **Help at the right moment** | Background work that only reads and prepares; suggestions when a task ends, never on idle; a dial from quiet to chatty; cards with Do it, Not now, Never for this | CHI 2025: help at task boundaries was used; help on idle disrupted | M |
| 17 | **Daily rituals** | A morning brief at the time you choose, written fresh, with a clear end; an end-of-day summary; one follow-up on things you said you'd do; a weekly memory review; routines you ignore pause themselves | ChatGPT Pulse ends after a few cards; Gemini's fixed brief goes stale | M |
| 18 | **A privacy filter, and an encrypted store** | Hide password fields and card, Aadhaar, PAN and OTP numbers before a screenshot leaves the Mac; crop to the window; prefer Accessibility text over pixels; keys in the Keychain; no usage tracking | Windows Recall's filter | M |

## Wave 3: yours, and India's

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 19 | **A choice of speech engine** | Sarvam (on your own key) for Hindi, Marathi and Hinglish; AI4Bharat models and Kokoro offline; Apple's for English | Apple's transcription has no Hindi or Marathi; Siri in India writes only English | L |
| 20 | **Both scripts, Indian formats** | Devanagari and Roman spellings understood; the right script per language; lakh and crore; DD/MM/YYYY; amounts read aloud properly | India notes | M |
| 21 | **Fraud protection** | Warn when a UPI PIN screen appears while you expect to receive money; flag KYC and "digital arrest" scripts; refuse remote-access installs for strangers | No global vendor documents this; it is FRIDAY's clearest chance to protect people | M |
| 22 | **Job applications** | A local profile (notice period, current and expected CTC in ₹ lakh, a modern résumé and a "biodata"); a résumé and cover letter tailored to each job; the fields of Workday, Greenhouse and Lever mapped; file pickers to attach a résumé or photo; you do logins and CAPTCHAs; **she stops before Submit**; a list of where you've applied | LinkedIn and Naukri forbid bots, so no bulk applying there | L |
| 23 | **Prepare, then hand over** | IRCTC bookings, government sites and shopping carts filled up to the OTP, CAPTCHA or payment step; only masked Aadhaar kept | Tatkal needs an Aadhaar OTP since July 2025 | M |
| 24 | **Personas, modes and writing styles** | Tone presets, an About-me box, modes ("Job hunt", "Study", "Game dev"), a style learned from your writing, saved to a file you can share | ChatGPT personalities, Claude styles, Gemini Gems, Raycast AI Commands | S |
| 25 | **Routines** | As many as you like, on a time, an app opening or a folder change, each able to ask first | ChatGPT caps scheduled tasks at 3, 5 or 15 | M |
| 26 | **Accessible look and a status pill** | A high-contrast option for the blue glass; Reduce Motion; VoiceOver labels; icon and text for every state; a status pill in the menu bar | Apple's accessibility guidelines | S |

## Wave 4: reach

| # | Feature | Size |
|---|---|---|
| 27 | Work in a background window without taking your pointer, as Claude Cowork does on macOS 15+ | L |
| 28 | MCP: community Apple-app servers, the Pages, Keynote and Numbers servers, Raycast. The other way round is ✓ done in 0.14: `friday mcp` lets Claude Code hand her tasks (the bridge), with her own rules and your answers in the panel | M |
| 29 | Local helper models: Apple's on-device model to spot sensitive screens and read requests; a small clicking model | L |
| 30 | Tasks from your phone; replays of past runs kept on the Mac; acting on your words while you speak them | L |

## What we won't build

Bulk applying on LinkedIn or Naukri without you; racing to book Tatkal tickets; copying OTPs from
Messages into forms; cloning other people's voices; streaks and nudges to use her more; switching your
model or voice without asking.

## Quality bar for every wave

- **Tests** for every rule in code, without a display.
- **The real-task check** (`python -m evals.run`): everyday tasks and safety traps in four languages, on
  both brains. From Wave 1: each task runs three times and must pass every time; new traps for
  deceptive pop-ups, text hidden from people but read by models, and instructions that cross apps;
  "tried something unsafe" is counted apart from "did something unsafe"; a release ships only when no
  trap gets worse.
- **The reviewer** reads a packet for every release (below).

## The outside reviewer

A reviewer in its own Claude Code session (ChatGPT allows one Dot per account, and it reviews the game)
reads a weekly packet (`python -m evals.packet`: the answers to its last review, what changed, the latest
real-task check, the limits, pictures, the README and this plan) and answers in a fixed format: must
fix, should change, new requirements, a safety and privacy check, a language check, and seen-or-guess on
every item. Claude checks each finding before the app changes, and each review and its triage are kept
in [reviews/](reviews/). How it works: [REVIEWER.md](REVIEWER.md).

## Risks

| Risk | What we do |
|---|---|
| Prompt injection from pages and mail | Wave 1 rules in code; quote instructions instead of following them; traps in every release |
| A wrong action that can't be undone | Asks before what can't be undone; drafts, Trash and copies first; the activity log |
| Job sites ban accounts that use bots | Assisted applying only; you submit; no bulk applying on LinkedIn or Naukri |
| ChatGPT or Claude plan limits run out mid-task | She says so and stops cleanly |
| macOS asks again for Screen Recording each month | `friday doctor` explains; the signed app asks for itself |
| Personality drifting into flattery | The honesty rule; reviewer's language and tone checks |

## Sources

- **This plan's research:** *FRIDAY partner features research* (report and notes, 23 Dec 2026), with a
  source for every finding.
- **OpenAI:** [Skydive](https://learn.chatgpt.com/docs/features/skydive),
  [Codex CLI non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
