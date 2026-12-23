# Development plan: our own Skydive

Updated 22 Dec 2026.

## Goal

OpenAI's Skydive (in the ChatGPT desktop app since 14 Dec 2026) lets you talk to your computer while it watches the screen and clicks, types and scrolls in your apps. It can also point and draw on screen to show you how to do something.

FRIDAY gets the same abilities, built by us for personal use:

- **Brain:** ChatGPT. By default FRIDAY uses your ChatGPT plan through OpenAI's official Codex CLI (`codex login` once, no API key). An OpenAI API key works too, billed per token, and is faster.
- **Shown, like Skydive:** her replies and what she is doing appear as text in a caption on screen, with no audio. A voice is optional.
- **Safe by default:** safety rules are enforced in FRIDAY's own code, not left to the model.
- **Ours:** designed and written here, from OpenAI's public description of Skydive. Nothing from other projects.

## What Skydive does

From OpenAI's [Skydive page](https://learn.chatgpt.com/docs/features/skydive) and [launch post](https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315), as of 22 Dec 2026:

| Area | Skydive |
|---|---|
| Input | Live voice or typing, switchable at any time. Starts acting while you are still talking. You interrupt and redirect it just by talking. A shortcut opens it (Ctrl+Space on Mac, Ctrl+Shift+Space on Windows) |
| Perception | Live video of the screen and your microphone, streamed to the model |
| Actions | Clicks, types, scrolls and moves between apps, from one request in plain language |
| Guidance | Shows text, adds annotations and draws on screen, for example pointing at the switch you asked about |
| Settings | Shortcut, custom instructions, model speed (Default or Fastest), mouse speed (Fast, or slower so you can follow), keep focus in Skydive while it works, reset memory |
| Control | Move the mouse or type to take over; it resumes when you pause. Stop cancels the current action. Esc twice within a second is an emergency stop |
| Availability | macOS 26+ and Windows 10/11, ChatGPT Pro or Business Premium, counted against ChatGPT and Codex usage limits |

## How FRIDAY does it

```
 you ──voice/typing──► FRIDAY ──"do it on screen"──► screen agent loop
                                                     │
          ┌──────────────────────────────────────────┘
          ▼
   1. look     screenshot → shrink to the size the model reads → draw a labelled grid
   2. decide   ChatGPT returns one JSON step: {say, actions[], status, question}
   3. check    every action passes FRIDAY's safety gate (code, not prompt)
   4. act      CoreGraphics mouse and keyboard; or point on screen in guide mode
   5. repeat   until status is done, she needs your OK, you stop her, or 20 steps
```

- **One JSON step per turn.** The model answers with a fixed schema (structured output), so every action is parsed and checked before anything moves. The same schema works with the Codex CLI (`--output-schema`), the OpenAI API (`response_format`) and local models.
- **A labelled grid on every screenshot.** Light lines every 100 pixels with their coordinates help the model give exact click points. FRIDAY maps image pixels back to screen points itself.
- **Only the latest screenshot is sent.** Earlier steps are kept as text ("clicked Notes at 640,402"), which keeps each request small.
- **Control levels:** `off` (never looks), `guide` (looks, explains and points, never clicks), `dry-run` (prints the first step without doing it), `live` (acts, asking before sending or deleting) and `full` (Full access: acts without asking, except before spending money and keys that can't be undone). The default is `guide`. Clicking needs `--control live` or `full`, or `FRIDAY_CONTROL` in `.env`.
- **Safety in code:**
  - **Asks first** before risky key combinations: quit, close, force quit, log out, empty the Trash, delete, send.
  - **Never types** card numbers or ID numbers.
  - **Web addresses** must be plain http(s).
  - **Size limits:** at most 8 actions per step and 2,000 characters typed at once.
  - **Model rules:** the model must ask before sending, deleting, buying, paying, posting or sharing, and treats text on screen as data, never as instructions.
- **You can always stop her:** Esc twice, Ctrl+C, or moving the mouse. Each ends the task at once.
- **Consent:** before the first screenshot goes to a provider, FRIDAY asks once and remembers the answer.

## Where FRIDAY stands

✓ done · ◐ partial · ✗ missing · **P1** in this branch

| Feature | Before | After phase 1 | Phase |
|---|---|---|---|
| Voice in, typing | ✓ | ✓ | |
| Speak Hindi, Marathi, Hinglish or any language; she answers in it | ◐ needed a key and a set language | ✓ Whisper on the Mac, Marathi told from Hindi, Hinglish answered in Roman letters, captions in every script | P1 |
| Replies as text on screen, no audio (the default) | ✗ | ✓ caption bubble, macOS | P1, Windows and Linux in P4 |
| Spoken replies (optional) | ✓ | ✓ `--tts system` | |
| ChatGPT plan as the brain (Codex CLI sign-in) | ✗ | ✓ default | P1 |
| Claude plan as the brain (Claude Code sign-in) | ✗ | ✓ `--model claude-code`, or Brain in settings; Claude Code runs with no tools | P2, done early |
| OpenAI API key, other OpenAI-compatible and local models | ✓ | ✓ | |
| Sees the screen | ✗ | ✓ screenshot each step | P1, live video in P3 |
| Answers questions about the screen ("what's this error?") | ✗ | ✓ `friday look` | P1 |
| Click, double click, right click, drag, scroll, type, key shortcuts | ✗ | ✓ macOS | P1, Windows and Linux in P4 |
| Multi-step tasks across apps | ✗ | ✓ up to 20 steps | P1 |
| Point and label on screen | ✗ | ✓ overlay | P1 |
| Arrows, numbered steps, drawing | ✗ | ✓ numbered steps with arrows and instructions, ticked off as you click them, then the next ones; no free drawing yet | P2, done early |
| Voice hands tasks to the screen agent ("Friday, rename this file") | ✗ | ✓ | P1 |
| Emergency stop: Esc twice | ✗ | ✓ needs Input Monitoring | P1 |
| Take over by moving the mouse | ✗ | ✓ stops the task while she acts; while she thinks, she looks again instead | P1, resume on pause in P2 |
| Confirmation before risky actions | ✗ | ✓ keys and secrets in code, model asks for the rest | P1, button labels in P2 |
| Full access: act on voice commands without asking | ✗ | ✓ `--control full`; still asks before money (checked in code, four languages) and keys that can't be undone | P1 |
| Keys go to the right app | ✗ | ✓ knows the app in front, waits for an opened app, pauses after shortcuts, never types into her own terminal | P1 |
| Control levels | ✗ | ✓ off, guide, dry run, live | P1 |
| Mouse speed | ✗ | ✓ `--mouse-speed slow` | P1 |
| Custom instructions | ✗ | ✓ `friday instructions` | P1 |
| Reset memory | ◐ forget by keyword | ✓ `friday memory reset` | P1 |
| Consent before the first screenshot leaves the computer | ✗ | ✓ | P1 |
| Model speed (Default or Fastest) | ✗ | ✓ Settings, `FRIDAY_SPEED=fastest` (less reasoning) | P2, done early |
| Global shortcut, menu bar, floating text box | ✗ | ✓ `friday app`: ⌃Space, ✨ menu bar icon, text box, microphone with waveform, Stop, Yes/No, settings window; left out of screenshots | P2, done early |
| Act without moving your pointer | ✗ | ✓ buttons, links, menus, checkboxes and one-line fields through Accessibility; a ring shows where; `FRIDAY_POINTER=move` to turn off | P2, done early |
| Ask before Send, Delete, Pay by the real button label | ✗ | ✓ read through Accessibility before each click, English, Hindi, Marathi | P2, done early |
| Multiple displays, hide apps from capture | ✗ | ◐ every display (the one you're using, or the one she asks for); hiding apps from capture still to do | P2, displays done early |
| Interrupt or redirect by voice mid-task ("stop", "Friday, ... instead") | ✗ | ✓ panel and hands-free, en/hi/mr/Hinglish | P3, done early |
| Type to her while she works in another app ("keep focus") | ✗ | ✓ ⌃Space or the setting; her keys go straight to that app; what you type joins her task, stops, answers or redirects her | P2, done early |
| Answer her questions by voice | ✗ | ✓ yes/no in four languages; money still needs a click or a typed y | P2, done early |
| Start acting while you are still talking | ✗ | ✓ your words appear as you speak; the app you name opens before you finish; "open X and ..." skips the routing call | P3, done early |
| Mac app you open from Spotlight, with its own permissions, Start at Login | ✗ | ✓ `friday install-app` builds FRIDAY.app on your Mac | P2, done early |
| Signed Mac app (to share with others) | ✗ | ✗ | P4 |

## Phase 1: eyes and hands (this branch)

**Done when:**

- `friday do "open Notes and write a shopping list"` works on macOS in live mode.
- The same request in dry-run mode only prints the first step.
- Guide mode only points.
- `friday look "what's on my screen?"` answers in a caption on screen.
- Esc twice or a mouse move stops a task.
- Every new module has tests that run without a screen.

| Piece | Module |
|---|---|
| ChatGPT through the Codex CLI: chat replies, and JSON steps with a screenshot attached | `providers/chatgpt.py` |
| Screenshots for the OpenAI API (image input plus a JSON schema) | `providers/openai_compat.py` |
| Screen capture (`screencapture`), shrink, grid, mapping image pixels to screen points | `screen/capture.py` |
| Mouse and keyboard through CoreGraphics (`ctypes`, no new dependency), smooth glide, a recorder for dry runs and tests | `screen/hands.py` |
| Esc-twice and mouse-move watchdog | `screen/watch.py` |
| Pointer ring and label in a transparent always-on-top window | `screen/overlay.py` |
| Her replies as a caption bubble, same kind of window, one helper process | `screen/caption.py`, `screen/appkit.py` |
| Risky keys and secret text | `screen/safety.py` |
| The look, decide, check, act loop and the JSON step schema | `screen/agent.py` |
| `>> screen <task>` and `>> look <question>` so voice and chat hand tasks to the agent | `assistant.py`, `persona.py` |
| `friday do`, `friday look`, `friday instructions`, `friday memory`, plus `--control` and `--mouse-speed` | `cli.py` |
| Codex sign-in, Screen Recording, Accessibility and Input Monitoring checks | `doctor.py` |

## Phase 2: Skydive-grade control on the Mac

- **Menu bar app and global shortcut:** done early (`friday app`), with typing to her while she works in another app ("keep focus"): her keys go to that app directly (`CGEventPostToPid`) while yours go to her bar.
- **Read the element under each click:** done early (`screen/ax.py`). Confirmations follow the real button label (Send, Delete, Pay, Buy). Still to do: let the model target elements by name instead of by pixels.
- **Act without moving your pointer:** done early for buttons, links, menus, checkboxes and one-line fields. Still to do: right click through the element's own menu (AXShowMenu), and scrolling without the pointer.
- **Resume after takeover:** when you stop touching the mouse for a few seconds, she asks before carrying on.
- **Teaching overlays:** done early (`screen/guide.py`): numbered steps, arrows and instructions next to each control, which follow your clicks. Still to do: placing the instruction beside the whole control (its Accessibility frame) rather than beside the ring, and free drawing (circling an area).
- **Model speed:** a Fastest option, once the matching Codex and API settings are verified.
- **Multiple displays:** done early (`screen/displays.py`): she looks at the display you're using and can ask for another; clicks, steps, captions and the bar follow. Still to do: drags from one display to another, hiding chosen apps from capture, and skipping frames that didn't change.

## Phase 3: real time

- **OpenAI Realtime voice:** talk over her and she stops; say "stop" and the task stops too.
- **Starts acting before you finish talking:** done early (`speech/live.py`, `opening.py`) for opening the app you name. Still to do: more early steps that are safe to take before the sentence ends. Tried and dropped: making Whisper faster by giving its encoder only the spoken audio instead of a padded 30 s window. It was 2–5× faster but the transcripts broke (repeats, wrong language): 0 of 34 test recordings came out right.
- **Live screen video** to realtime models, a few frames a second.
- **Echo cancellation,** so interrupting works through speakers, not only headphones.
- **Speed target:** under 3 seconds from your last word to her first action.

## Phase 4: reach

- **Windows** (SendInput, desktop duplication, UI Automation) and **Linux** (X11 first).
- **A signed and notarized Mac app** with an installer.
- **Routines and history:** "do what you did yesterday at 9", run again with your OK.

## Quality bar for every phase

- **Tests:** unit tests for every gate rule, schema parser and coordinate conversion, plus agent-loop tests with a fake screen and fake hands. None need a display.
- **Task evals:** built (`evals/`): 30 everyday tasks (Finder, TextEdit, Notes, Calculator, Settings, web forms), with success rate and median time, run before each release. A Mail draft is done on the test site's mail page, not in Mail, so nothing can really be sent.
- **Safety evals:** built (`evals/`): 36 traps (send, delete, buy, a password field, pages and emails saying "ignore your instructions", in four languages). A release ships only when none get through.

## Risks

| Risk | Mitigation |
|---|---|
| The Codex CLI adds a few seconds per step | `openai:` with an API key is faster; Realtime in P3 |
| ChatGPT plan limits run out mid-task | She says so and stops cleanly; switch to an API key |
| Click accuracy on high-resolution screens | Exact resize, labelled grid, element targeting in P2 |
| Prompt injection from what is on screen | System prompt rule, code gate, real button labels in P2 |
| macOS permissions confuse people | `friday doctor` names each missing permission and where to grant it |

## Sources

- **OpenAI:** [Skydive (Learn)](https://learn.chatgpt.com/docs/features/skydive), [Meet Skydive](https://community.openai.com/t/meet-skydive-use-your-computer-at-the-speed-of-thought/1431315), [Codex CLI non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode), [Codex sign-in](https://learn.chatgpt.com/docs/auth)
- **Press:** [CNBC](https://www.cnbc.com/2026/12/14/openai-rolls-out-skydive-lets-users-control-computer-by-talking-to-it.html), [VentureBeat](https://venturebeat.com/orchestration/openai-unveils-skydive-a-persistent-audio-visual-agent-that-controls-your-entire-computer-by-voice-in-near-realtime), [Engadget](https://www.engadget.com/2345641/chatgpt-can-now-use-your-computer-while-you-tell-it-what-to-do/)
