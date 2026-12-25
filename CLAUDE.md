# SKIPPER: instructions for Claude

SKIPPER is a personal assistant for the Mac (Python 3.10+, PyObjC): it sees the screen, uses apps and
replies on screen. It was called FRIDAY before 0.15.

## Start here

1. Read `docs/HANDOVER.md`: where things stand, what is open, what comes next.
2. For what to build and in which order, `docs/DEVELOPMENT_PLAN.md`. For the code's layout, "How it works"
   in `README.md`. For the outside reviewer, `docs/REVIEWER.md`.

## Commands

```bash
.venv/bin/python -m pytest                                                      # all tests; no screen, mic or account needed
.venv/bin/python -m pytest tests/test_safety.py                                 # one file
uvx ruff check --select E4,E7,E9,F src tests evals docs/brand/make_logo.py      # lint
```

## Rules

- **This repository is public.** Never commit secrets, personal data, screenshots of the owner's screen or
  private notes. `previews/`, `reports/` and `research_notes/` stay on this Mac.
- **Never run the development `skipper` without `SKIPPER_HOME` set.** Without it, the first run renames the
  live `~/.friday` folder to `~/.skipper` and the installed FRIDAY loses its settings and memory.
- **`python -m evals.run` takes over the mouse and keyboard** and uses real apps: only when the owner says
  the Mac is free.
- **Never weaken a safety rule to make a task or a test pass**: no typing passwords, codes, PINs or card
  numbers, no pressing Submit, no payments or trades, and a question before what can't be undone.
- A new feature comes with its tests, and with the README updated where it describes the behaviour.
  What users will notice also goes in `src/skipper/CHANGES.md`.
- Say plainly what was tested only with stand-ins and what was tried on a real screen.
- Ask before pushing, opening or merging a pull request, or reinstalling the app.

## Before you finish

Run the tests and the lint check, then update `docs/HANDOVER.md` (replace what is out of date; keep it to
about a page).
