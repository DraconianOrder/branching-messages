#!/bin/sh
# Double-click (macOS) to start the conversation app. Close the window to stop it.
cd "$(dirname "$0")" || exit 1
if ! command -v uv >/dev/null 2>&1; then
  [ -x "$HOME/.local/bin/uv" ] && PATH="$HOME/.local/bin:$PATH"
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "uv isn't installed. See \"Setting up\" in README.md."
  read -r _
  exit 1
fi
exec uv run convotree
