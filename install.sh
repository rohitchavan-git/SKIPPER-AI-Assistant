#!/bin/sh
# SKIPPER in one line (plan Q10):
#   curl -fsSL https://raw.githubusercontent.com/rohitchavan-git/SKIPPER-AI-Assistant/main/install.sh | sh
# What it does, in order: checks this is a Mac; installs uv (Astral's official installer) if it's missing;
# installs SKIPPER as the `skipper` command, without torch, which the speech recogniser lists but never uses;
# makes SKIPPER.app in ~/Applications; opens it. Nothing else is changed, and nothing runs as root.
set -eu

REPO="https://github.com/rohitchavan-git/SKIPPER-AI-Assistant"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "SKIPPER's screen control is for macOS. On other systems: uv tool install \"skipper-ai-assistant @ git+$REPO\""
  exit 1
fi

if ! command -v uv >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/uv" ]; then
  echo "Installing uv (Astral's Python tool manager)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
UV="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"

echo "Installing SKIPPER…"
OVERRIDES="$(mktemp)"
echo "torch; sys_platform == 'never'" > "$OVERRIDES"
"$UV" tool install --force --python 3.12 --overrides "$OVERRIDES" "skipper-ai-assistant[voice] @ git+$REPO"
rm -f "$OVERRIDES"

SKIPPER="$("$UV" tool dir --bin)/skipper"
echo "Making SKIPPER.app…"
"$SKIPPER" install-app
open "$HOME/Applications/SKIPPER.app"
echo "Done. SKIPPER is open: his icon is in the menu bar, and the welcome window walks you through the rest."
echo "Updates: menu bar icon > Check for Updates, or: skipper update"
