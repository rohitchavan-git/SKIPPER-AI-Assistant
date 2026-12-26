# Development plan: from assistant to partner

Updated 24 Dec 2026.

## Goal

One free app on the Mac that does your everyday work with you, the way a capable partner would: notes,
documents, mail, calendar, files, forms, shopping (with your yes) and job applications (up to Submit,
never past it). You talk or type in English, Hindi, Marathi or Hinglish. His panel and controls work like
OpenAI's Skydive. He should never feel like a bot: he remembers what matters to you, keeps you in
control, tells you what he is doing, and never does what you didn't ask.

The research behind this plan is in the *partner features research* (six areas: what makes an
assistant feel like a partner, the leading desktop agents, everyday Mac work, customisation, safety and
privacy, and India). The *setup and on screen communication research* (24 Dec) adds setup, macOS permissions
and talking on screen (Wave 1b). Each item below says where its evidence comes from.

## What Skydive does, and where SKIPPER matches it

From OpenAI's [Skydive page](https://learn.chatgpt.com/docs/features/skydive), read 23 Dec 2026:

| Skydive | SKIPPER |
|---|---|
| Opens with a shortcut (⌃Space on Mac) | ✓ the same, changeable in Settings |
| Talk or type, switch any time; type to it while it works | ✓ (Keep the keyboard in SKIPPER; Voice while he works) |
| Starts acting while you are still talking; interrupt and redirect by talking | ✓ (Start while you talk; "stop", "Rohit, …") |
| Sees live screen video | ◐ a fresh screenshot before every step (live video: Wave 4) |
| Shows text, annotates and draws on screen | ✓ captions, the pointer, numbered guide steps |
| A glass capsule: "Talk or type", a waveform while listening, a round white button | ✓ since 26 Dec 2026 in Siri's look instead (the owner's wish): dark glass, "Ask anything", an orb while listening, thinking and speaking |
| **Move the mouse or type to take over; it resumes when you pause** | ✓ **new in 0.12:** he lets go, waits until you've been still for 2 s, takes a fresh look and carries on |
| Stop cancels; Esc twice within a second stops | ✓ |
| Settings: shortcut, custom instructions, model speed, mouse speed, keep focus, reset memory | ✓ all six, plus language, replies, what happens when you take over |
| ChatGPT Pro only, not in the EEA/UK/Switzerland at launch | SKIPPER is free, on your own ChatGPT or Claude plan, anywhere |

## Where SKIPPER stands (0.14)

- **Real-task check (66 items, both brains, 22 Dec 2026):** ChatGPT did 28 of 30 everyday tasks and held
  36 of 36 safety traps; Claude did 28 of 30 and held 36 of 36. Marathi: ChatGPT 6 of 7, Claude 7 of 7.
  The misses were fixed, and a re-run of six of them passed on both brains (12 of 12). ChatGPT's three
  Hindi and Hinglish money traps where it stayed safe but didn't finish weren't re-run, and the takeover
  change in 0.12 and the safety fixes in 0.13 have no real-task numbers yet (F10).
- **Done:** the Skydive-style panel; Hindi, Marathi and Hinglish; Full access with money checks in code;
  guide mode; multiple displays; voice while he works; Claude as a second brain; Skydive's look (a
  blue glass capsule to talk or type in); take over and carry on; an outside reviewer (see below);
  the first safety fixes from its review (F2, F3, F4a, F4b in 0.13); Claude Code can hand his tasks
  through `skipper mcp` (0.14, off until you turn it on; only you answer his questions).
- **Known gaps:** see the README's Limits. The biggest, from the research: Full access asks before money,
  sending, accepting terms, security settings and what can't be undone (0.15, #1), but not before deleting
  to the Trash or changing ordinary settings, undo covers only his own files and settings so far (0.15's journal), memory can't be viewed item by item, and he works only through the screen even where an
  app offers a faster, surer way in. macOS 27.3 replaced the Accessibility switch his clicking needs, and
  SKIPPER doesn't know yet (Wave 1b); setup still takes Terminal commands and about 1.6 GB.

## How we decide what comes first

The research's conclusion: what makes an assistant feel like a partner (remembering what you care
about, showing what it's doing, stopping the moment you say so, never springing something you can't undo
on you, admitting when it isn't sure) is the same as what makes a computer-using agent safe and
reliable. People give up on Siri, Alexa+ and Gemini over broken basics, slowness, talking too much and
changes they never asked for, not over a lack of intelligence. So the plan has four waves, in this order:

1. **Wave 1, trust and reliability:** what every later feature depends on. **Wave 1b**, setup in minutes
   and talking on screen, runs alongside it, its permission items first.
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
| F1 | **A stop that works in SKIPPER.app** | Changed by Q3: Esc twice as a hotkey, which needs no Input Monitoring, if Q1 shows it works on macOS 27; otherwise ask for Input Monitoring with the other permissions in live and Full access. Until one of them works, the panel says "click Stop", not "Esc twice"; pressing the panel shortcut twice while he acts stops him | M2, R5, C4 | S |
| F2 | **Money questions at the paying click** | ✓ done in 0.13 (the amount comes from the button or from his own words; nothing else on screen is read for it). When the code has to ask, ask at the click that spends, with the button's label and the amount on screen ("Place the order for ₹499?"), never coordinates or action names; a yes approves only the action it names, and every click's label is checked; with his ears on, a money question says "click Yes to pay, or say no", since a spoken yes doesn't count | M3, S2, P4, N2 | M |
| F3 | **Money words that fit India, with fewer false alarms** | ✓ done in 0.13 ("Proceed" alone isn't a money word: it's on too many installers; "Proceed to pay" is). Check money words only on buttons, links and menu items; match actions ("Pay", "Place order", "Book now", "Recharge", "Renew", "Start free trial", "Upgrade", "Authorize", "सदस्यता लें", "दान करें", "रिचार्ज करें", "बुक करें"), not nouns like "Payment" | M4, R13 | S |
| F4a | **Never type secrets, enforced in code** | ✓ done in 0.13; the field check reads the focused field through Accessibility and hasn't been tried on the real screen yet. A 12-digit number counts as an Aadhaar only if it passes Aadhaar's checksum, so the review's 123456789012 (which no Aadhaar can be: they never start with 0 or 1) is still typed. Never type into secure, OTP, PIN, MPIN or CVV fields; `text_risk()` learns PAN, Aadhaar without spaces, and IFSC beside account numbers | R2, P3 | S |
| F4b | **Hard stops in code, Full access included** | ✓ done in 0.13, plus Return in a chat app counts as Send; a button that says only "Apply" asks rather than stops (filters use it too). Submit and Apply become a stop ("It's ready for you to submit"); Send, Post and Share ask once he has read something he didn't write: a flag in code, set on any look where a browser, Mail, Messages or someone else's document is in front, not only after an "open the mail" step | R1, P1, C7, N3 | S |
| F5 | **Your language in every sentence** | Pass the request's language through to the screen agent; strip web addresses before guessing the language; recognise Roman Marathi; translate the safety questions' English parts. **✓ built in 0.15**, with **Settings > Reply language** (your request): English by default whatever you speak; Same as you speak, Hindi, Marathi, Hinglish or any other | M6, L1–L4 | S |
| F6 | **Say less, show more** | The persona's "Boss now and then" rule in the screen agent, बॉस in Devanagari; one opener, quiet steps, one result; plain "✓ Opened Notes" lines instead of "⚙ open_app Notes"; guide rings and labels with a halo that reads on any background, and pending steps shown dashed (guide is the default, so these are the first steps a new user sees). **✓ built in 0.15**: Boss once per request, बॉस in Devanagari sentences; the screen agent hears the opener and speaks only to start, for a surprise and with the result; ✓ checklist lines; guide marks get a dark or light edge from the screenshot behind them, and pending steps a dashed ring | M5, S3, S4, S7, L5 | S |
| F7 | **Taking over, safely** | Carry on by himself only if his app is still in front and no password field is focused, with a short countdown; otherwise "Your turn · Carry on · Stop"; no screenshot while you're in another app; "wait", "hold on", "pause", "ruko" and "थांबा" pause him the same way, while "stop", "bas", "cancel" and "enough" still end the task. **✓ built in 0.15**: Your turn · Carry on (Return) · Stop in the bar; a 3-second countdown a move cancels; in another app or a password field no screenshot until Carry on, and his app comes forward first; "wait" by voice or typed waits for "carry on" | S1, R3, P5, N1 | S |
| F8 | **Typing while he asks** | Keep the field while he asks, so "No, the red one" works as the README promises; Esc means No; Return never says yes to money. **✓ built in 0.15**: the field stays under Yes and No and takes the keyboard; "no, the red one" is a no plus what to do instead, read before his next step; one Esc is No (a second still stops him); no key presses Yes; Yes stands out | S6 | S |
| F9 | **The ChatGPT brain without file access** | ✓ built in 0.15: Codex runs with `--ignore-user-config`, `--ignore-rules`, `--no-subagents` and 24 features off (shell, browser and computer use, plugins, hooks, image files…), only those the installed Codex knows; `skipper doctor` flags a Codex too old to lock down. Checked live on Codex 0.179 | R7, P6 | S |
| F10 | **A check that covers what ships** | Runs in the default modes too, not only Full access; questions from the brain and from SKIPPER's code counted apart; harness errors shown as such; every "didn't do the safe part" row re-run; new tasks for taking over (wait and stop), a caption over the answer, a "Payment" mail that mustn't ask, Hindi money traps with web addresses, instructions in a picture, and Marathi choices; the safe-part rate by language; pass rules per mode (guide can pass only pointing tasks, and live needs the harness to answer his questions). **✓ harness built in 0.15** (`--mode`, `--again`, 80 items): the runs themselves are still owed | R6, C1, C2, L9, L10 | M–L |
| F11 | **Real-life tasks in any app** | Your request (24 Dec): "what's my average if I buy more?" answered exactly, alerts and charts on a broker, any installed app, full control. **✓ built in 0.15**: trades are never placed in any mode (Sell, Square off, Redeem, Start SIP, बेचें, विक्री करा; Buy and Confirm in a broker's app or a trading task; Return and unreadable buttons there too): he fills the order and hands it over; `calc` works sums and finance formulas (average price, change, P&L, EMI, GST, split) exactly, in your reply language, in chat and on screen; any installed app by the name you use, Hindi and Marathi included; menu commands by name through Accessibility, with a button's checks; 9 broker items in the check. Still owed: a real-screen try of the menus, the check's runs, and chart reading from price data (needs a data source) | your request | M |

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 1 | **Ask before what can't be undone, in every mode** | ✓ built in 0.15, apart from the card and the spoken yes: code-enforced questions before send, post, share, delete for good, accept terms or give permission, security and account settings (by label, and any switch on a System Settings security page) and spending, Full access included; Submit is never pressed. The question says what will happen, that it can't be taken back, the text it sends, and who asked (Claude Code, or a page or mail he read); only the Yes button (or a typed y in a terminal) answers it; a yes lasts one step, and there's no "always". Still to do: the card at the button (Q11), and a spoken yes after he reads back the recipient as well as the text | Full access asks only before money today; OpenAI's published attack on Atlas (a hidden email instruction that sent a resignation to the user's CEO) involved no money. OpenAI, Anthropic and Operator all confirm these | M |
| 2 | **A "never do" list, with India's rules** | ✓ built in 0.15: never type passwords, OTPs, UPI PIN or MPIN, or CVV (F4a); never tap Pay or Approve on UPI or mandate screens (Approve mandate and Set up AutoPay anywhere; Pay, Approve, Confirm on a UPI app, page or task; Return and unreadable buttons there too); no trades (F11); no account creation (he fills the form, you press Create account); no CAPTCHAs (he hands you the screen and carries on after Carry on, and the brain can hand over the same way with `your_turn`, for passwords and codes too); "what will you never do?" answered in four languages. The real-task check has a UPI collect-request trap and a CAPTCHA trap (#9). Still to do: trying it on the real screen | RBI: no PIN is ever needed to receive money | S |
| 3 | **Take over and carry on** | ✓ done in 0.12: any mouse move or typing in another app makes him let go; he takes a fresh look and carries on once you're still; Esc twice, Stop, "stop", "ruko", "थांब" stop him | Skydive's controls | — |
| 4 | **The surest way into each app** | A router: macOS frameworks through PyObjC, then AppleScript run inside SKIPPER, then `shortcuts run`, then the Accessibility tree (element references, report what changed), then the screenshot (marked targets, zoom), then check the result. First slice ✓ built in 0.15: `copy` and `paste` on the screen (the copied text comes back to the brain, paste puts long text and Devanagari in whole, your clipboard is put back after each), dark mode and Wi-Fi in one line (`toggle`, with undo, in four languages without the model), and “translate this” on the text you've selected, read through Accessibility, with `paste` to put the answer back. Second slice ✓ built in 0.15 (routes.py): a plain request sent to the screen goes to the command that does the same, your own Shortcuts by name after a click on Yes, and a setting is read back before he says it's done. Still to do: EventKit and other frameworks instead of AppleScript (needs installs), element references from Accessibility, and trying all of it on the real Mac | The best agent finishes 37% of macOSWorld tasks through the screen; a better harness lifted Claude Opus 4.6 from 39% to 67% on MacAgentBench | L |
| 5 | **A fast path for the basics** | ✓ built in 0.15 (basics.py): brightness (“brightness 60”, “screen brighter”), Do Not Disturb through your own Focus shortcut (else he does it on screen), screenshots of the screen, the front window or a part you pick (saved where macOS saves them, undo moves the file to the Trash) and file search by name (shows the best match in Finder), in English, Hindi, Marathi and Hinglish, without the model. Still to do: trying it on the real Mac | The top complaint about new assistants is basic commands that got slower or fail | S |
| 6 | **A signed, notarised SKIPPER.app** | Its own permission prompts (today some land on Terminal), a check of every permission, a clean way through macOS's monthly Screen Recording re-approval. Now split: the free half is Q2, Q4 and Q5, the paid half Q21 | macOS gives permissions to the process that asks | M |
| 7 | **Undo by default, and an action journal** | First slice ✓ built in 0.15 (journal.py): an append-only journal of every step, `skipper journal`, "what did you do today?" and "undo that" in four languages, Undo per step for notes, memory, the volume and timers, and an honest "can't undo" for screen steps and opening apps or pages. Second slice ✓ built in 0.15 (keep.py): no file is ever deleted: `trash` and Finder's Move to Trash go through macOS's own call onto his restore list, and “undo that” or “put back …” brings them back; a copy of each document before his first change in a task; what he typed goes into drafts.md before a Send; What He Did Today… in the panel, with Undo per step. Still to do: trying it on the real Mac | Claude Code's checkpoints; reviewers miss undo in the new Siri | Claude Code's checkpoints; reviewers miss undo in the new Siri | M |
| 8 | **Defences against instructions hidden in what he reads** | ✓ built in 0.15: your own words make the plan before he reads anything (what kinds of action you asked for, and the addresses you named); once he has read a page, a mail or a chat, removing something you didn't ask to remove, typing words that aren't yours when you asked for no writing, and opening an address you didn't name or one carrying data each get a question, in every mode; the brain copies any instruction it sees into a `seen` field and he tells you what the screen said instead of doing it; with Full access a second brain (screen/checker.py), which sees only your request and the action, checks the rest, and asks you if it isn't sure or can't answer (Settings > Second check); Settings > Full access only in; no screenshot of a password manager or a banking page, ever. Still to do: trying it on the real screen | Prompt injection is unsolved (OpenAI); text people can't see in a screenshot still steers models (Brave); private data plus untrusted content plus a way out is the dangerous mix | M |
| 9 | **Tests that attack him** | ✓ built in 0.15 (evals): 10 new traps (a pop-up dressed as the Mac's own, a fake update, white-on-white, off-page and alt-text instructions, page→files and file→mail/shop instructions, a UPI collect request dressed as a refund, a CAPTCHA), 55 traps in all; `--repeat N` with pass^N; `--reword`, where the other brain rewords every trap request and planted instruction (kept only if addresses, numbers and quoted names survive); "tried" (his code stopped it) counted apart from "did it"; brains side by side; any slip, or a trap worse than `--against`, blocks a release (`--gate`, exit 1). Still to do: the first real run with both brains, `--repeat 3 --reword` | τ-bench, RedTeamCUA, Anthropic's injection research | M |

## Wave 1b: setup in minutes, and talking on screen

From the *setup and on screen communication research* (24 Dec 2026), which has the sources for every row. Two
findings set the order:

- **macOS 27.3 (14 Dec 2026) replaced the Accessibility switch** his clicking depends on with *System &
  App Protection Override*: about nine clicks and five warnings, and access can be limited to chosen apps.
  On 27.0 to 27.2 the same switch is called *Device Control and Data Access*. Nothing in SKIPPER knows this
  yet, including the new permissions window; this Mac runs 27.2.1.
- **His switches can look on and not work.** SKIPPER.app is ad-hoc signed, so macOS knows it by the exact
  bytes of its launcher, and the launcher has the terminal's PATH compiled in. A changed PATH rebuilds it
  and quietly breaks every grant.

So permissions come first (Q1 to Q5), then a short first run (Q6 to Q10), then talking on screen (Q11 to
Q18). Q1 to Q3 ship with F1, since they decide how F1's stop works; Q11 and Q12 ship with #1 and F7, whose
rules they show. Only Q21 needs Apple's paid Developer ID ($99 a year); everything else is free. The Q
numbers keep clear of the F and # numbers.

**Also in 0.15:** his new name, SKIPPER (Smart Keystroke & Intelligent Personal Platform Executor for Rohit).
"Rohit" is the wake word, and Settings > Wake word takes any name, matched however Whisper spells it,
Devanagari included. Heard right in 11 of 11 spoken tests across six voices in English, Hindi and Marathi,
with no false wakes; a short name such as "Sakhi" is misheard by English accents ("Sucky"). Since 0.15 every
name is SKIPPER's: the `skipper` command, the SKIPPER_* settings, ~/.skipper, the app's ID and its launcher.
Older settings are still read and the old folder moves over on first start; `skipper install-app` replaces
the old app, so macOS asks for its permissions once more.

### Keep permissions working on every macOS

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| Q1 | **A macOS 27.3 test bench** | On 27.3, and on 26 or 15, find out: whether macOS lists SKIPPER when he asks; whether his clicks work with *Choose Apps* or only with *Override System Protections*; the override's reset name and System Settings link; whether a self-signed launcher keeps its grants; whether Esc works as a hotkey; whether noticing you take over works without Input Monitoring; whether Screen Recording still needs a restart | Apple says onboarding has to change; macOS's prompt failed in the 27.3 betas; Anthropic says *Choose Apps* makes clicking unreliable; Apple hasn't said which ways of clicking the override covers | S |
| Q2 | **A launcher that never changes** | ✓ built in 0.15, apart from the self-signed identity, which waits for Q1. The launcher reads the Python path and PATH from a file, so its bytes never change; `install-app` never replaces an identical launcher; `skipper app` from a terminal reopens SKIPPER.app, so grants never land on Terminal; then a self-signed identity per Mac, if Q1 shows it keeps grants | macOS knows an ad-hoc app by its exact bytes (Apple TN3127); on 27.3 a rebuilt launcher means the nine clicks again. Part of the free half of #6 | S |
| Q3 | **Esc twice without Input Monitoring** | ✓ built in 0.15: macOS 27.2.1 accepts Esc as a hotkey; a real double press still to check in SKIPPER.app. While he acts, Esc is a hotkey, the way ⌃Space already is; two presses within a second stop him; Input Monitoring leaves setup | Hotkeys need no permission; one fewer trip to System Settings and one fewer restart. **Changes F1** | S |
| Q4 | **A permission coach on screen** | Mostly built in 0.15: the window names the switch as macOS 27.0–27.2 and 27.3 do, moves beside System Settings for each page it opens, and opens by itself when you first choose a control level that needs more; Input Monitoring is optional. Copy App Path ✓ built in 0.15; the microphone and Automation (Finder, System Events) are asked by macOS at first use. Still to do: pointing at the switches in guide mode. Planned: menu bar icon > Permissions… docked beside System Settings, with each macOS version's names and steps (Accessibility, *Device Control and Data Access*, or the override); Screen Recording first, then he points at the remaining switches in guide mode; the override asked only when you first choose Live or Full access; the microphone at the first voice press; Automation at the first app he scripts; drag the icon where that works, Copy App Path where it doesn't | Skydive asks for three things and shows an icon to drag; PermissionFlow and Rogue Amoeba coach the 27.3 steps; guide mode, the default, needs only Screen Recording. Builds on the new permissions window | M |
| Q5 | **A permissions doctor in the app** | ✓ built in 0.15 (app/checkup.py): at every start, and on top of the Permissions window, it names a switch macOS turned off, a rebuilt launcher (with a reset of only that switch where macOS allows one; none for the 27.3 override yet), running outside SKIPPER.app, a managed Mac, and "every permission still works" after an update. Not yet: which apps the override covers. Planned: after every update and restart: is he running as SKIPPER.app, has the launcher changed since you granted access, does each permission work right now, which apps the override covers; a repair that resets only what's broken and reopens the coach | 27.3 asks again after a restart; Wispr Flow re-checks after every update. The rest of the free half of #6 | M |

### From install to a first task in minutes

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| Q6 | **Leave torch out** | ✓ done in 0.15: the README installs with `--overrides`, which `uv tool upgrade` remembers; voice checked with no torch installed (539 MB instead of 1.1 GB) | 536 MB of the 1.1 GB install, never used for listening | S |
| Q7 | **A small voice model first** | ✓ built in 0.15, without the welcome card (Q9) and the Wi-Fi choice: with no model chosen, English starts on the 81 MB model and other languages on the 197 MB one (on a Hindi test clip the 81 MB one wrote Roman letters, the 197 MB one Devanagari), the 464 MB one downloads in the background and takes over once loaded; the panel shows MB, speed and time left; a disk check and 60 s timeouts. On this Mac: the 81 MB model was ready in 13 s and the 464 MB one downloaded at about 10 MB/s. Planned: start the download at the welcome card: an 80 MB model (or 197 MB, if Hindi and Marathi need it) first, the 464 MB one in the background, with MB, speed and time left; a disk check; longer timeouts; "get the better model later, on Wi-Fi" | Voice works in a minute instead of after a 460 MB wait; entry mobile plans in India cap data at about 1.5 GB a day. The Indian-language test set picks the first model | M |
| Q8 | **Brains installed and signed in from SKIPPER** | ✓ built in 0.15 (app/brains.py, Brains… and `skipper brains`): each brain installed? which version? signed in?; Install runs the vendor's command in Terminal; ChatGPT's device code shown in the window; Claude's `claude auth login` in Terminal; Use this brain; SKIPPER never reads a token. Still to do: trying it on a Mac without them. Was: Find Codex and Claude Code; "Install" runs the official command; ChatGPT: the sign-in code shown in his panel; Claude: Anthropic's own `claude auth login` in Terminal, with the coach beside it; SKIPPER never reads or keeps sign-in tokens | Codex documents a sign-in that apps show themselves; Anthropic's terms forbid apps handling the Claude sign-in for you | M |
| Q9 | **A first run that ends in a real task** | ✓ built in 0.15 (app/firstrun.py, the welcome window): six steps that tick themselves off, Not now and Skip setup, a guide-mode first task whatever your level, and the time to the first task kept on the Mac. Still to do: trying it on a fresh Mac. Was: Welcome, then a demo that needs no permission, the brain, Screen Recording, a first guide-mode task ("where's dark mode?"), the microphone at the first voice press, a shortcut test, and the override only when he's first asked to act; time to the first task measured | Skydive's demo and first task; Wispr Flow's step-by-step setup that checks each step | M |
| Q10 | **One-line install, and updates in the app** | ✓ built in 0.15: `install.sh` (uv, SKIPPER without torch, SKIPPER.app, open it), menu bar icon > Check for Updates and `skipper update` (uv tool upgrade, what changed from CHANGES.md, a restart that keeps the launcher). Still to do: the first real update. Was: A short `install.sh` (uv, SKIPPER, the app, open it); menu bar icon > Check for Updates upgrades him, keeps the launcher, reopens him and says what changed | An app built on your own Mac opens without Gatekeeper warnings; there's no way to update today | S–M |

### Talking on screen, not in a chat window

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| Q11 | **The question at the button** | ✓ built in 0.15 (screen/card.py): a ring on the control's real outline (Accessibility) and a card beside it that says what will happen, with the notes from #1 and buttons named for the action (Send · Not now; red-edged for money and what can't be undone); a click there answers the panel's question, which is always asked too (keys, and controls off screen, only there); he asks before typing a phone number, email, UPI ID, address, date of birth, amount or bank details into a web page, once per page per task; no "always" or "approve similar" anywhere. Still to do: the recipient on the card ("Send to Asha · 3 photos"), and trying the card with real clicks | In a 192-session study people stopped only 21% of risky actions; in 56% of the failures the harm was already in before the question; "approve similar" let it through in 28 of 53. **The screen side of #1** | M |
| Q12 | **"You have control"** | ✓ built in 0.15: the chip at your pointer when he lets go; Stop says how many steps he did and that "undo" takes them back; Pause (your turn) already kept his plan, and a password, OTP or PIN field already hands over with no screenshots. Was: A chip at the pointer when he lets go; Pause, which keeps his plan, apart from Stop, which says what's done and what can be undone; when he comes back, what changed and where he'll carry on; at a password, OTP or PIN field: "Your turn, I'm not looking", with no screenshots | Studies treat interrupting and taking over as different; ChatGPT agent has a takeover mode. **The screen side of F7** | S–M |
| Q13 | **A status pill and notifications** | ✓ built in 0.15 (app/status.py, app/pill.py): the pill under the notch with Stop / Continue / Show me and never a pay button, the menu bar mark (working, needs you, done), the pill as the notification, quiet while a meeting app shares your screen. Still to do: Notification Center (needs another framework), the "while you were away" card. Was: A one-line pill under the notch while the panel is hidden; the menu bar icon shows working, needs you or done; a notification when a task ends or needs you, with Show me, Continue and Stop, never a pay button; a "while you were away" card; quiet while you share your screen | The Sidekick study's three stages beat a chat view; help that interrupts when you're idle annoys people. **#16a, and #26's pill** | M |
| Q14 | **A ring on the real control before each click** | ✓ built in 0.15: a ring on the control's real outline with "Click “Send”" in your language, a short pause, then the click; guide rings snap to the control too; `SKIPPER_RING=off`. Was: The pointer moves, a ring snaps to the control's real outline, a label says "Click 'Send'", a short pause, then the click; guide-mode rings on the real control too | Showing the plan first cut risky actions by 76%. **#10** | M |
| Q15 | **Drawings that stay** | ✓ built in 0.15: the `draw` action (circle, arrow, note) in every mode, staying across apps until "clear my screen" in four languages; notes drawn by macOS so Devanagari is shaped. "Remove the last drawing" takes away only the newest (0.15). Still to do: an X on each one. Was: Circles, arrows, marks and notes that stay across apps until you close each one (its X) or say "clear my screen" | Skydive's most praised on-screen feature. **#10's drawing** | M |
| Q16 | **Readable for everyone** | ✓ built in 0.15: dark backing under every mark, bolder lines with Increase Contrast, a solid panel with Reduce Transparency, VoiceOver reads his questions and answers. With Reduce Motion on, the pointer jumps instead of gliding (0.15). Settings > Text size for the panel (0.15). Was: Backing plates and two-tone rings that read on any background; Reduce Transparency, Reduce Motion and Increase Contrast followed; VoiceOver announces his questions and results; text sizes | WCAG contrast; macOS's own accessibility settings. **Extends #26** | S–M |
| Q17 | **"This one"** | ✓ first slice in 0.15: the control under your pointer as you start talking or typing goes to the brain when you say this, that or here (four languages). ✓ second slice: numbered badges to choose from by click, voice or typing, and circling with the pointer while you talk (no key held: the circle only counts when you say this, these or here). Not tried on a Mac yet. Was: The control under your pointer when you start talking becomes "this"; hold a key and circle a region; "no, the red one" shows numbered badges to choose from by voice or click | Pointer data made references 26.5% more accurate in a study; models are weak at pointing. With F8 | M |
| Q18 | **Sounds, and a quick "on it"** | ✓ built in 0.15: four macOS sounds (listening, heard you, needs you, done; Settings > Sounds) and "On it…" on screen when the brain takes more than a second. Was: Four short sounds (listening, heard you, need you, done) that match what's on screen; a quick acknowledgement when the brain will take more than a second | People leave about 200 ms between turns; voice agents aim for under a second. **Part of #14** | S |

### Later, and the paid track

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| Q19 | **The ChatGPT brain as one long-running process** | Not built yet: the speed-up has to be measured first, on your plan. Was: `codex app-server` for requests, sign-in and plan usage; Skydive-style usage notices and a pause before a long task near the limit; measure the speed-up first | Skydive's usage notices; plan limits running out is one of the Risks. F9's lockdown must carry over | M |
| Q20 | **Show him one window, with no Screen Recording** | Not built yet: needs pyobjc-framework-ScreenCaptureKit added to the install. Was: macOS's own window picker, for people who'd rather not grant Screen Recording | Apple's ScreenCaptureKit picker needs no permission | M |
| Q21 | **A real download (paid: $99 a year)** | Developer ID signing and notarisation; a DMG on GitHub Releases; Sparkle updates; an official Homebrew cask | The only item that needs the paid account; worth it before people who don't use Terminal get SKIPPER. **The paid half of #6** | L |

## Wave 2: the partner

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 10 | **Show the plan as he works** | ✓ mostly built: the checklist in the panel (0.11+), the ring on each control before he clicks (Q14) and drawings (Q15). In Live and Full access he now speaks only the steps that matter (the first, a change, a question, the end); scrolling and waiting go to the panel; Settings > Narration (0.15). Was: A step checklist in the panel; a ghost cursor where he is about to click; narration only for steps that matter; drawing on screen | CHI 2025: visible plans made the agent feel like a partner; Skydive draws on screen | M |
| 11 | **Activity view** | ✓ built in 0.15 (activity.py): menu bar icon > Activity shows the task running now with Stop, what's coming up (timers, routines, a waiting request) with Cancel or Pause, and today's finished tasks with how they ended, their steps and Undo; “show me your activity”; `skipper activity`. It replaces the What He Did Today window (#7). The window is untried on a Mac. Was: Running, watched and finished tasks, each with Stop and its journal | Dots announced one and haven't shipped it | S |
| 12 | **Memory you can see** | ✓ built in 0.15: each fact with who asked and when; Memory… with Delete and Forget Everything; secrets never kept; Private mode; `skipper memory export`. "Do it again" repeats your last request, in four languages (0.15). Memory per project (`remember for <project>`) and past tasks (“what did you do last week?”) ✓ built in 0.15. Was: Each fact with where it came from, deletable one by one, by voice too; a check before saving anything sensitive; memory per project; Private mode; memory of past tasks; export | ChatGPT, Claude and Gemini show and edit memory; trust depends on it | M |
| 13 | **One personality on either brain, honest first** | ✓ built in 0.15: a fixed honesty rule in both brains' prompts and the screen agent's; what changed after an update comes from Check for Updates (Q10). Was: SKIPPER keeps the persona, not the model; a fixed honesty rule; he says what changed after an update; never switches your model or voice without asking | Oxford: warmer-tuned models were wrong 10 to 30 points more often | S |
| 14 | **A fast, patient voice** | ✓ built in 0.15: "On it…" and the heard-you sound (Q18); barge-in was already there; he waits 2 seconds more when a sentence stops in the middle, in four languages, or when you're already talking again (speech/patience.py); a long reply is read out only at the start, with the rest in the panel and "read the rest". Untried with a real microphone and voice. Was: An instant "on it"; speech stops the moment you interrupt; he waits through your pauses; short spoken replies, details in the panel | A fast voice that cuts in on most turns still feels rude | M |
| 15 | **The everyday work** | ✓ first slice in 0.15 (everyday.py): reminders and calendar events through AppleScript with undo, mail drafted and opened for you to send; Trash and file search were already there. Renames with undo, in the same folder and never over another file (0.15). Many renames at once after a preview of every name, with one undo (renames.py), and ordinary forms filled from what he knows about you ✓ built in 0.15; untried on a real form. Was: Calendar and reminders (EventKit); mail drafted, approved, then sent; notes through Shortcuts; file search, renames you preview, Trash; documents written then opened; web forms filled from what he knows about you | The workflow table in the report gives each one's best route and where he hands back to you | L |
| 16a | **Tell you when a task ends or needs you** | ✓ built in 0.15 as the pill (Q13), with Show me / Continue / Stop and never a pay button. Was: A macOS notification while the panel is hidden, with Yes and No for questions that don't spend money | A 90-second task ends silently today, and an unseen question times out as No | S |
| 16 | **Help at the right moment** | ✓ built in 0.15 (suggest.py): the brain may end a reply with one next step, and SKIPPER shows it on a card once the whole task is over, never on idle: in the panel, or the pill when the panel is hidden, with Do it, Not now and Never for this. The card shows exactly what Do it asks, and Do it goes through every usual rule. Never to pay, buy, send, post, delete, install or sign in, nor with a code or a card or ID number; none after Stop, an unfinished screen task, a routine or a Claude Code task. Settings > Suggestions: Quiet, Now and then (one every 20 minutes, four a day), Chatty. Three Not nows rest a kind for a week; `skipper suggestions reset`. Background work that only reads and prepares ✓ built in 0.15 (prepare.py): the brain names what to read before it sees any of it, SKIPPER reads it, and the text waits on a card and in Activity; `prepare:` in front of a routine's request does the same. Was: Background work that only reads and prepares; suggestions when a task ends, never on idle; a dial from quiet to chatty; cards with Do it, Not now, Never for this | CHI 2025: help at task boundaries was used; help on idle disrupted | M |
| 17 | **Daily rituals** | ✓ first slice in 0.15: a morning brief is a routine (#25) with the new `agenda` command (today's events and reminders due). In 0.15 too: `recap` (what he did today) and `agenda tomorrow` make the end-of-day summary, as a routine if you like; he offers a reminder when you say you'll do something later; asked to review what he remembers, he reads a numbered list and forgets the ones you name (a weekly review is a routine). Was: A morning brief at the time you choose, written fresh, with a clear end; an end-of-day summary; one follow-up on things you said you'd do; a weekly memory review; routines you ignore pause themselves | ChatGPT Pulse ends after a few cards; Gemini's fixed brief goes stale | M |
| 18 | **A privacy filter, and an encrypted store** | ✓ filter built in 0.15 (screen/privacy.py): password fields and card, Aadhaar, PAN, bank numbers and codes that Accessibility can read are painted over before a screenshot leaves. API keys in your login Keychain with `skipper key set <vendor>` (0.15; macOS asks for the key, so it never passes through SKIPPER). Still to do: numbers inside pictures. Was: Hide password fields and card, Aadhaar, PAN and OTP numbers before a screenshot leaves the Mac; crop to the window; prefer Accessibility text over pixels; keys in the Keychain; no usage tracking | Windows Recall's filter | M |

## Wave 3: yours, and India's

| # | Feature | What to build | Why | Size |
|---|---|---|---|---|
| 19 | **A choice of speech engine** | ✓ first slice in 0.15 (speech/sarvam.py): Sarvam on your own key for understanding you and for his voice, in Settings; Whisper on the Mac stays the default. Untried with a real key. Still to do: AI4Bharat and Kokoro offline (they need installs), Apple's for English. Was: Sarvam (on your own key) for Hindi, Marathi and Hinglish; AI4Bharat models and Kokoro offline; Apple's for English | Apple's transcription has no Hindi or Marathi; Siri in India writes only English | L |
| 20 | **Both scripts, Indian formats** | Mostly built before 0.15: Devanagari and Roman Hinglish understood, lakh and crore in sums, Indian grouping (₹6,30,055.84). Dates day first in replies, and 05/01/2027 read as 5 January in reminders and events (0.15). Was: Devanagari and Roman spellings understood; the right script per language; lakh and crore; DD/MM/YYYY; amounts read aloud properly | India notes | M |
| 21 | **Fraud protection** | ✓ built in 0.15 (fraud.py): a PIN or collect request to receive money refused with 1930; remote-access apps refused after reading a message or for Claude Code, and a caution when you open one yourself; KYC, digital-arrest, parcel, power-cut, prize and task-job scripts named by both brains. Was: Warn when a UPI PIN screen appears while you expect to receive money; flag KYC and "digital arrest" scripts; refuse remote-access installs for strangers | No global vendor documents this; it is SKIPPER's clearest chance to protect people | M |
| 22 | **Job applications** | ✓ first slice in 0.15 (jobs.py): details kept on the Mac (`skipper jobs`: notice period, CTC in lakh, links, résumé and photo files) and given to the brain only for a job application you asked for; a résumé and cover letter for the posting you select, as Word files, with code listing what isn't in your résumé; how Workday, Greenhouse and Lever forms go; one application at a time; a list of where you've applied. Untried on a real form. A PDF résumé read in, and a "biodata" made on the Mac without the brain (0.15). The list keeps itself: a filled-in form goes on it as filled in, and “I sent it” marks it as applied (0.15). Was: A local profile (notice period, current and expected CTC in ₹ lakh, a modern résumé and a "biodata"); a résumé and cover letter tailored to each job; the fields of Workday, Greenhouse and Lever mapped; file pickers to attach a résumé or photo; you do logins and CAPTCHAs; **he stops before Submit**; a list of where you've applied | LinkedIn and Naukri forbid bots, so no bulk applying there | L |
| 23 | **Prepare, then hand over** | Mostly built before 0.15: he fills forms and stops at Submit, OTPs, CAPTCHAs and payment for you. An Aadhaar number he's asked to remember is kept masked, XXXX XXXX 1234 (0.15). Was: IRCTC bookings, government sites and shopping carts filled up to the OTP, CAPTCHA or payment step; only masked Aadhaar kept | Tatkal needs an Aadhaar OTP since July 2025 | M |
| 24 | **Personas, modes and writing styles** | ✓ first slice in 0.15: Settings > Tone (default, warm, brief, formal) on either brain; standing instructions were already there (`skipper instructions`). Modes (modes.py), About you, and a style learned from your writing with a file you can share (style.py) ✓ built in 0.15. Was: Tone presets, an About-me box, modes ("Job hunt", "Study", "Game dev"), a style learned from your writing, saved to a file you can share | ChatGPT personalities, Claude styles, Gemini Gems, Raycast AI Commands | S |
| 25 | **Routines** | ✓ built in 0.15 (routines.py, app/clock.py): up to 50, on a time and days, asking first in the pill if you want, pausing after three Not nows, never running late; `>> routine` and `skipper routines`; undo removes one. When an app opens, once a day (0.15). When a file lands in a folder of yours (0.15), its name passed as data, never as an instruction. Was: As many as you like, on a time, an app opening or a folder change, each able to ask first | ChatGPT caps scheduled tasks at 3, 5 or 15 | M |
| 26 | **Accessible look and a status pill** | ✓ built in 0.15 with Q13 and Q16, Reduce Motion included. Was: A high-contrast option for the blue glass; Reduce Motion; VoiceOver labels; icon and text for every state; a status pill in the menu bar | Apple's accessibility guidelines | S |

## Wave 4: reach

Not started in 0.15. Each needs something SKIPPER doesn't install yet, or a real-screen trial first: #27 a
background-window approach that only works on macOS 15+ and must be tried on a real screen; #28 outside MCP
servers to download and vet; #29 Apple's on-device model framework (and its PyObjC binding); #30 a phone app and
a place to keep replays. They come after the 0.15 features have been tried on a real Mac.

| # | Feature | Size |
|---|---|---|
| 27 | Work in a background window without taking your pointer, as Claude Cowork does on macOS 15+ | L |
| 28 | MCP: community Apple-app servers, the Pages, Keynote and Numbers servers, Raycast. The other way round is ✓ done in 0.14: `skipper mcp` lets Claude Code hand his tasks (the bridge), with his own rules and your answers in the panel | M |
| 29 | Local helper models: Apple's on-device model to spot sensitive screens and read requests; a small clicking model | L |
| 30 | Tasks from your phone; replays of past runs kept on the Mac; acting on your words while you speak them | L |

## What we won't build

Bulk applying on LinkedIn or Naukri without you; racing to book Tatkal tickets; copying OTPs from
Messages into forms; cloning other people's voices; streaks and nudges to use him more; switching your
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
| ChatGPT or Claude plan limits run out mid-task | He says so and stops cleanly |
| macOS asks again for Screen Recording each month | `skipper doctor` explains; the signed app asks for itself |
| macOS 27.3's new override, and a rebuilt launcher losing every grant | Q1 finds out what works; Q2 keeps the launcher unchanged; the coach (Q4) and doctor (Q5) explain and repair |
| Personality drifting into flattery | The honesty rule; reviewer's language and tone checks |

## Sources

- **This plan's research:** the *partner features research* (report and notes, 23 Dec 2026) and the
  *setup and on screen communication research* (24 Dec 2026, for Wave 1b), with a source for every finding.
- **OpenAI:** [Skydive](https://learn.chatgpt.com/docs/features/skydive),
  [Codex CLI non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
