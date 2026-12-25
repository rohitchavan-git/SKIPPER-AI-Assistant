---
name: project-status
description: Give the owner a short status of SKIPPER - what is done, what is unsaved or not on GitHub, what is open and what to do next. Use for "status", "where are we" or "what's next".
---

Read only: change, commit and push nothing.

1. Read `docs/HANDOVER.md`.
2. Run `git status -sb`, `git log --oneline -5`, `git log --branches --not --remotes --oneline`, and
   `gh pr list` if it works.
3. If the handover and git disagree, trust git and say which line of the handover is out of date.

Answer in plain English on less than a page: **Working now**, **Not saved to GitHub yet**, **Waiting for
you**, and **Next step** (one recommendation). Name the tests as run only if you ran them.
