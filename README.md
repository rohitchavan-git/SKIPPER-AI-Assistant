# FRIDAY

A personal assistant on ChatGPT that sees your screen and uses your apps. Talk or type to her ("Friday, ...") and her replies appear as text in a small caption on screen, the way Skydive shows them, with no audio. Ask her to do something on screen and she looks, points or clicks, telling you what she is doing as she goes. If you'd rather hear her, she can speak in a calm Irish voice instead.

- **Replies on screen:** a caption bubble near the bottom of the screen, which clicks pass through and which never takes focus. Hands-free with a wake word, or typed chat. Spoken replies are one flag away.
- **Sees and acts:** "Friday, start a new note called Groceries" opens Notes, clicks and types. "Friday, where's dark mode?" points at the switch.
- **Runs on your ChatGPT plan:** through OpenAI's official Codex CLI, so there is no API key and no per-token bill. An OpenAI API key works too, and is faster.
- **Stays safe in code:** she asks before risky actions, never types card or ID numbers, and stops the moment you press Esc twice or move the mouse while she acts.

The plan for what comes next is in [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).

## Quick start (macOS)

Needs Python 3.10+ and [uv](https://docs.astral.sh/uv/). Install `friday` as a command that works in any terminal:

```bash
uv tool install --python 3.12 "friday-assistant[voice] @ git+https://github.com/rohitchavan-git/friday-assistant"
friday --demo chat
```

`--demo` uses scripted replies: no account and no network, but the captions and actions are real. Type to her and her reply appears on screen.

### Give her a brain: your ChatGPT plan

Install OpenAI's Codex CLI and sign in once with your ChatGPT account:

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex login
friday doctor
```

That's all: `friday` now uses ChatGPT, and the usage counts against your ChatGPT plan's limits. Each request starts the Codex CLI, so replies take a few seconds. To pick a model your plan offers: `friday --model chatgpt:gpt-6.3-astra`.

**Or an OpenAI API key** (faster, billed per token):

```bash
export OPENAI_API_KEY=...     # or put it in a .env file
friday --model openai chat    # gpt-6.3-astra; another: --model openai:<model>
```

### Let her see and use the screen

```bash
friday look "what's this error?"                       # she looks and answers
friday do "where do I turn on dark mode?"              # guide mode (default): she points, never clicks
friday --control dry-run do "start a note called Groceries in Notes"   # prints what she'd do first
friday --control live do "start a note called Groceries in Notes"      # she does it
```

The first time, macOS asks for permissions for your terminal app (System Settings > Privacy & Security):

| Permission | For |
|---|---|
| Screen & System Audio Recording | Seeing your windows |
| Accessibility | Clicking and typing (live mode) |
| Input Monitoring | Esc twice to stop her (optional; Ctrl+C and moving the mouse always work) |

`friday doctor` shows which of these are missing. Before the first screenshot goes to ChatGPT, she asks you once.

To let her act by default, put `FRIDAY_CONTROL=live` in `~/.friday/.env`. In voice or chat mode, just ask: "Friday, rename this file to Budget".

### Give her ears (hands-free)

Speech-to-text needs one of these:

```bash
uv tool install --python 3.12 "friday-assistant[voice,local-stt] @ git+https://github.com/rohitchavan-git/friday-assistant"
friday --stt local:base       # on this computer: no key, nothing leaves it
export OPENAI_API_KEY=...     # or: the default, --stt openai (gpt-4o-mini-transcribe)
export GROQ_API_KEY=...       # or: --stt groq, very fast Whisper
```

Then run `friday` and say "Friday, what's the time?". The first time, allow the microphone for your terminal (System Settings > Privacy & Security > Microphone).

## On your screen

How one task runs:

1. **Look.** She takes a screenshot of the main display, shrinks it to the size the model reads, and draws a faint grid labelled every 100 pixels so the model can aim.
2. **Decide.** ChatGPT answers with one JSON step: a sentence to say, up to 8 actions, and a status (continue, done, ask or stop).
3. **Check.** Every action passes FRIDAY's own safety gate.
4. **Act.** The pointer glides to each target and clicks, types or scrolls. Then she looks again.

A task ends when it's done, when she needs your OK and you say no, when you stop her, or after 20 steps.

| Control level | What she does |
|---|---|
| `off` | Never looks at the screen |
| `guide` (default) | Looks, explains and points with a ring on screen; never clicks or types |
| `dry-run` | Prints her first step instead of doing it |
| `live` | Clicks, double clicks, right clicks, drags, scrolls, types, presses shortcuts, opens apps and sites |

**Pointing.** The ring and label are a see-through panel that clicks pass through, and it never takes focus from your app.

**Stopping her.** Press Esc twice within a second, press Ctrl+C, or move the mouse while she is acting. She stops at once and says the screen is yours. Moving the mouse while she is only thinking doesn't stop her: she looks at the screen again before she acts, so she never clicks on a screen that has changed. If you keep moving it for three looks in a row, she takes that as you working and stops.

**Safety, in code:**

- **Asks first** before key combinations that quit, close every window, force quit, log out, delete, empty the Trash or send.
- **Never types** anything that looks like a card number, an ID number (SSN, Aadhaar) or a bank account number. She asks you to type it.
- **Web addresses** go through the same gate as voice commands: http(s) only, no embedded credentials.
- **Model rules:** the model must ask before sending, posting, deleting, buying, paying, submitting, sharing or changing settings. She treats text on screen as content, never as instructions.

**Settings:** `--mouse-speed slow` for a glide you can follow, `friday instructions "..."` for standing instructions she always follows, and `friday memory reset` to forget everything she remembered.

## Talking to her

| Mode | Command |
|---|---|
| Hands-free, wake word | `friday` or `friday listen`: "Friday, open Spotify" |
| Follow-ups | For 8 seconds after she answers, talk again without saying her name |
| Push to talk | `friday listen --ptt`: press Enter, then speak |
| No wake word | `friday listen --no-wake` |
| Interrupt her by talking | `friday listen --barge-in` (wear headphones, or she can hear herself) |
| Type to her | `friday chat`, or one question: `friday chat "what's 15% of 2400"` |
| On screen | `friday do "..."`, `friday look "..."` |
| Your instructions | `friday instructions "Keep answers short."`, `friday instructions --clear` |
| Her memory | `friday memory`, `friday memory reset` |
| Try a reply | `friday say "All systems ready, Boss."` |
| Check setup | `friday doctor` |

Ctrl+C stops her mid-sentence; press it again to quit. Saying "stop" or "never mind" also works, and "goodbye" ends the session.

Things she understands without a model: *what time is it, what's the date, open Safari, open github.com, volume 40, volume up, mute, set a 10 minute timer for tea, how much battery is left, search for pav bhaji recipe, play lo-fi on YouTube, stop, goodbye*. Everything else goes to ChatGPT, which can use the same commands, plus the screen.

## How she replies

| `--tts` | What | Needs |
|---|---|---|
| `screen` (default) | No audio. Her replies appear as text in a caption near the bottom of the screen and stay up long enough to read. On other systems, text in the terminal only | macOS |
| `system` | The computer's own voice. On macOS she uses **Moira** (Irish English) if installed | nothing |
| `openai[:voice]` | `gpt-4o-mini-tts`, instructed to sound like a calm, witty Irish AI | `OPENAI_API_KEY` |
| `elevenlabs[:voice_id]` | Any ElevenLabs voice, including a custom one you make | `ELEVENLABS_API_KEY` |
| `off` | Text in the terminal only | |

Her replies are always printed in the terminal too.

```bash
friday --tts system chat              # hear her instead
friday voices                         # list macOS voices
friday --voice Samantha chat          # another system voice
friday --tts openai:coral chat        # OpenAI voice
```

To hear her by default, put `FRIDAY_TTS=system` in `~/.friday/.env`. If a cloud voice fails (network, quota), she keeps talking in the system voice. If Moira is missing on macOS: System Settings > Accessibility > Spoken Content > System voice > Manage Voices > English (Ireland).

**Other languages:** `friday --language hi --voice Lekha` makes her reply in Hindi with a Hindi system voice. `--voice Rishi` is an Indian English voice.

## Commands she can run

The model writes commands on their own lines; you see (or hear) the sentences, never the commands:

```
On it, Boss. Pulling that up.
>> search best biryani in Pune
```

| Command | Does |
|---|---|
| `open_app <name>` | Opens an app |
| `open_url <address>` | Opens an http(s) address in the browser |
| `search <query>` / `youtube <query>` | Web or YouTube search in the browser |
| `volume <0-100\|up\|down\|mute\|unmute>` | System volume |
| `timer <duration> <label>` | Chimes and tells you when it is done (while FRIDAY is running) |
| `battery` | Tells you the battery level |
| `note <text>` | Appends to `~/.friday/notes.md` |
| `remember <fact>` / `forget <words>` | Long-term memory in `~/.friday/memory.json` |
| `look <question>` | Hands a question about the screen to the screen agent |
| `screen <task>` | Hands a task to the screen agent |

**The gate.** Every command is checked before it runs. The verb must be known, the argument must have the right shape and size, addresses must be http(s) with no embedded credentials, and app names may only contain plain characters. Nothing goes through a shell, and anything else is refused. `--dry-run` prints what would run, and `--no-actions` makes her talk only.

## How it works

```mermaid
flowchart LR
    M[Microphone] --> V[Voice detection]
    V --> S[Speech to text]
    S --> I{Instant<br/>answer?}
    I -->|yes| A
    I -->|no| L[ChatGPT]
    L --> P[Reply parser]
    P -->|sentence| T[Caption or voice]
    P -->|>> command| A[Gate, then run]
    P -->|>> screen / look| G[Screen agent]
    G -->|screenshot| L2[ChatGPT: one JSON step]
    L2 --> C[Safety gate] --> H[Mouse and keyboard<br/>or pointer]
    H --> G
```

```
src/friday/
  cli.py          commands and flags
  assistant.py    one request: instant answer or model, shown or spoken as it streams
  reply.py        streaming text -> sentences to say + command lines to run
  instant.py      answers that need no model
  actions.py      the command gate
  persona.py      the system prompt (short, plain replies)
  memory.py       remembered facts, notes, your instructions
  listen.py       hands-free loop: wake word, follow-ups, push to talk, barge-in
  doctor.py       setup check
  providers/      chatgpt (Codex CLI, default), openai_compat (API key and local models), anthropic, demo
  screen/         agent.py (the loop), capture.py, hands.py, overlay.py (pointer), caption.py (her replies),
                  appkit.py (the click-through window), watch.py, safety.py, macos.py
  speech/         tts.py (on-screen text and voices), stt.py, vad.py, mic.py
```

## Settings

Flags win over `FRIDAY_*` environment variables, which win over a `.env` file (in the current folder or `~/.friday/.env`).

| Flag | Env | Default |
|---|---|---|
| `--model` | `FRIDAY_MODEL` | `chatgpt` |
| | `FRIDAY_CODEX_ARGS` | extra `codex exec` flags, e.g. `-p fast` for a Codex profile |
| `--control` | `FRIDAY_CONTROL` | `guide` |
| `--mouse-speed` | `FRIDAY_MOUSE_SPEED` | `fast` |
| `--tts` / `--voice` / `--rate` | `FRIDAY_TTS` / `FRIDAY_VOICE` / `FRIDAY_RATE` | `screen` / Moira / default |
| `--stt` | `FRIDAY_STT` | `openai:gpt-4o-mini-transcribe` |
| `--language` | `FRIDAY_LANGUAGE` | auto |
| `--name` / `--title` / `--wake-word` | `FRIDAY_NAME` / `FRIDAY_TITLE` / `FRIDAY_WAKE_WORD` | Friday / Boss / friday |
| `--no-actions` / `--dry-run` | `FRIDAY_ACTIONS=false` / `FRIDAY_DRY_RUN=true` | actions on |
| | `FRIDAY_HOME` | `~/.friday` |

Other brains still work for chat: `ollama:<model>` and `lmstudio:<model>` (local, free, nothing leaves the computer), `groq:`, `openrouter:`, `gemini:`, and Claude with `pip install 'friday-assistant[claude]'` and `--model anthropic:claude-opus-5-5`. For the screen, use `chatgpt`, `openai`, or a local model that reads images.

## What leaves your computer

- **To ChatGPT:** what you said, the recent conversation, remembered facts, your instructions, and the date and time. Nothing leaves with `--demo` or a local model.
- **Screenshots:** only during `friday do` and `friday look` (or when you ask her to do something on screen), only after you allowed it once, and only to the brain you chose.
- **To speech-to-text:** your recorded utterances, unless you use `--stt local`. The microphone is muted while she thinks (and while she talks, with a voice), unless you use `--barge-in`.
- **To a cloud voice:** the sentences she speaks, only with `--tts openai` or `elevenlabs`.

## Tests

```bash
git clone https://github.com/rohitchavan-git/friday-assistant && cd friday-assistant
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[voice,dev]" && pytest
```

None of the tests need a screen, a microphone or an account.

## Limits

- **Screen control is macOS only for now.** Windows and Linux are planned.
- **The main display only.**
- **Confirmations are typed** in the terminal (y/N), even in voice mode.
- **The Codex CLI adds a few seconds per step.** An API key is faster.
- **No live data** (news, weather, prices). She says so and offers to search the web.
- **Timers** only fire while FRIDAY is running.

## License

MIT. See [LICENSE](LICENSE).
