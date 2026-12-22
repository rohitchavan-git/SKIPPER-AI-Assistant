# FRIDAY

A personal voice assistant that answers out loud. Say "Friday, ..." and she replies in a calm Irish voice, starting to speak as soon as her first sentence exists. She can open apps and sites, search, set timers, change the volume, take notes and remember things about you.

It borrows the architecture of [freefall](https://github.com/walidboulanouar/freefall) (a voice and screen agent), trimmed to a voice assistant, with spoken replies as the main feature:

| From freefall | Here |
|---|---|
| Model streams one command per line, each runs as soon as its line is complete | The reply streams; each **sentence is spoken** as soon as it is complete, and `>> command` lines run as soon as they are complete |
| Instant commands with no model call | Time, date, open, volume, timers, battery, search, stop and goodbye answer in about a millisecond, with no key needed |
| Any model through one `vendor:model` string | `anthropic:claude-opus-5-5` (default), Haiku, OpenAI, Groq, OpenRouter, Gemini, Ollama, LM Studio, `demo` |
| Safety gate on every action, dry run | Every command is checked before it runs; `--dry-run`, `--no-actions` |
| Energy VAD with an adaptive noise floor | The same idea, for the hands-free microphone |
| `doctor` | `friday doctor` says what is missing and how to fix it |

It does not control the mouse and keyboard the way freefall does. It talks.

## Quick start (macOS, Linux, Windows)

Needs Python 3.10+ and [uv](https://docs.astral.sh/uv/). Install `friday` as a command that works in any terminal:

```bash
uv tool install --python 3.12 "friday-assistant[voice] @ git+https://github.com/rohitchavan-git/friday-assistant"
friday --demo chat
```

Or work on the code:

```bash
git clone https://github.com/rohitchavan-git/friday-assistant && cd friday-assistant
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[voice,dev]"
friday --demo chat
```

`--demo` uses scripted replies: no key and no network, but the voice and actions are real. Type to her and she answers out loud.

### Give her a brain (Claude)

```bash
brew install anthropics/tap/ant
ant auth login        # browser sign-in to the Claude Console; or: export ANTHROPIC_API_KEY=...
friday chat
```

The Console account is separate from a claude.ai plan; API use is billed to the Console organization.

The default model is `claude-opus-5-5` at low effort. For the quickest, cheapest replies use Haiku:

```bash
friday --model anthropic:claude-haiku-5-5 chat
```

### Give her ears (hands-free)

Speech-to-text needs one of these:

```bash
export OPENAI_API_KEY=...                    # default: --stt openai (gpt-4o-mini-transcribe)
export GROQ_API_KEY=...  && friday --stt groq    # very fast Whisper
uv pip install -e ".[local-stt]" && friday --stt local:base   # on this computer, no key, nothing leaves it
```

Then:

```bash
friday               # say "Friday, what's the time?"
```

On macOS, allow microphone access for your terminal the first time (System Settings > Privacy & Security > Microphone).

Put keys in a `.env` file (copy `.env.example`) instead of exporting them each time.

## Talking to her

| Mode | Command |
|---|---|
| Hands-free, wake word | `friday` or `friday listen`: "Friday, open Spotify" |
| Follow-ups | For 8 seconds after she answers, talk again without saying her name |
| Push to talk | `friday listen --ptt`: press Enter, then speak |
| No wake word | `friday listen --no-wake` |
| Interrupt her by talking | `friday listen --barge-in` (wear headphones, or she can hear herself) |
| Type, she speaks | `friday chat`, or one question: `friday chat "what's 15% of 2400"` |
| Hear the voice | `friday say "All systems ready, Boss."` |
| Check setup | `friday doctor` |

Ctrl+C stops her mid-sentence; press it again to quit. Saying "stop" or "never mind" also works, and "goodbye" ends the session.

Things she understands without a model: *what time is it, what's the date, open Safari, open github.com, volume 40, volume up, mute, set a 10 minute timer for tea, how much battery is left, search for pav bhaji recipe, play lo-fi on YouTube, stop, goodbye*. Everything else goes to the model, which can use the same commands.

## Her voice

| `--tts` | What | Needs |
|---|---|---|
| `system` (default) | The computer's own voice. On macOS she uses **Moira** (Irish English) if installed | nothing |
| `openai[:voice]` | `gpt-4o-mini-tts`, instructed to sound like a calm, witty Irish AI | `OPENAI_API_KEY` |
| `elevenlabs[:voice_id]` | Any ElevenLabs voice, including a custom one you make | `ELEVENLABS_API_KEY` |
| `off` | Text only | |

```bash
friday voices                         # list macOS voices
friday --voice Samantha chat          # another system voice
friday --tts openai:coral chat        # OpenAI voice
friday --tts elevenlabs:<voice-id>    # ElevenLabs voice
```

If a cloud voice fails (network, quota), she keeps talking in the system voice. Cloud voices synthesize the next sentence while the current one plays, so there are no gaps.

If Moira is missing on macOS: System Settings > Accessibility > Spoken Content > System voice > Manage Voices > English (Ireland).

**Other languages:** `friday --language hi --voice Lekha` makes her reply in Hindi with a Hindi system voice, and tells speech-to-text to expect Hindi. `--voice Rishi` is an Indian English voice.

## What she can do on your computer

The model writes commands on their own lines; you hear the sentences, never the commands:

```
On it, Boss. Pulling that up.
>> search best biryani in Pune
```

| Command | Does |
|---|---|
| `open_app <name>` | Opens an app (macOS `open -a`, Windows start, Linux a program on PATH) |
| `open_url <address>` | Opens an http(s) address in the browser |
| `search <query>` / `youtube <query>` | Web or YouTube search in the browser |
| `volume <0-100\|up\|down\|mute\|unmute>` | System volume (macOS, Linux with PulseAudio/PipeWire) |
| `timer <duration> <label>` | Chimes and tells you when it is done (while FRIDAY is running) |
| `battery` | Reads the battery level out loud |
| `note <text>` | Appends to `~/.friday/notes.md` |
| `remember <fact>` / `forget <words>` | Long-term memory in `~/.friday/memory.json`, given to the model every time |

**The gate.** Every command, whether the model or the instant grammar wrote it, is checked before it runs. The verb must be known, the argument must have the right shape and size, addresses must be http(s) with no embedded credentials, and app names may only contain plain characters. Nothing goes through a shell, and anything else is refused. `--dry-run` prints what would run; `--no-actions` makes her talk only.

**Adding a command:** add the verb to `VERBS` and validate it in `check()` (`src/friday/actions.py`), implement `_run_<verb>()`, and list it in `COMMANDS` (`src/friday/persona.py`).

## How it works

```mermaid
flowchart LR
    M[Microphone] --> V[Energy VAD<br/>adaptive noise floor]
    V -->|utterance| S[Speech to text]
    S --> W{Wake word<br/>or follow-up?}
    W -->|yes| I{Instant<br/>grammar}
    I -->|match| A
    I -->|no match| L[Model stream]
    L --> P[Reply parser]
    P -->|sentence| T[Speaker<br/>prepare + play threads]
    P -->|>> command| A[Gate, then run]
    A -->|result| T
    T --> O[Your speakers]
```

```
src/friday/
  cli.py          commands and flags
  assistant.py    one request: instant answer or model, spoken as it streams
  reply.py        streaming text -> sentences to say + command lines to run
  instant.py      answers that need no model
  actions.py      the gate and the commands
  persona.py      the system prompt (she knows everything is spoken)
  memory.py       remembered facts and notes
  listen.py       hands-free loop: wake word, follow-ups, push to talk, barge-in
  doctor.py       setup check
  providers/      anthropic (official SDK), openai_compat (httpx), demo
  speech/         tts.py (voices + Speaker), stt.py, vad.py, mic.py
```

## Settings

Flags win over `FRIDAY_*` environment variables, which win over a `.env` file (in the current folder or `~/.friday/.env`).

| Flag | Env | Default |
|---|---|---|
| `--model` | `FRIDAY_MODEL` | `anthropic:claude-opus-5-5` |
| `--effort` | `FRIDAY_EFFORT` | `low` |
| `--tts` / `--voice` / `--rate` | `FRIDAY_TTS` / `FRIDAY_VOICE` / `FRIDAY_RATE` | `system` / Moira / default |
| `--stt` | `FRIDAY_STT` | `openai:gpt-4o-mini-transcribe` |
| `--language` | `FRIDAY_LANGUAGE` | auto |
| `--name` / `--title` / `--wake-word` | `FRIDAY_NAME` / `FRIDAY_TITLE` / `FRIDAY_WAKE_WORD` | Friday / Boss / friday |
| `--no-actions` / `--dry-run` | `FRIDAY_ACTIONS=false` / `FRIDAY_DRY_RUN=true` | actions on |
| | `FRIDAY_FOLLOW_UP_S` | 8 |
| | `FRIDAY_HOME` | `~/.friday` |

## What leaves your computer

- **To the model** (Claude by default): what you said, the recent conversation, remembered facts, the date and time. Nothing goes out with `--demo` or a local Ollama/LM Studio model.
- **To speech-to-text:** your recorded utterances, unless you use `--stt local`. The microphone is muted while she thinks and talks unless you use `--barge-in`.
- **To a cloud voice:** the sentences she speaks, only with `--tts openai` or `elevenlabs`.

## Tests

```bash
uv pip install -e ".[dev]" && pytest
```

## License

MIT. See [LICENSE](LICENSE).

## Limits

- She has no live data (news, weather, prices). She says so and offers to search the web.
- Timers only fire while FRIDAY is running.
- Barge-in without headphones can pick up her own voice.
- Windows volume control is not implemented.
