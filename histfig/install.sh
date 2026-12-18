#!/bin/sh
# Link the histfig skill into Claude Code (and Codex if its skills dir exists).
set -eu
SKILL_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for target in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  parent=$(dirname "$target")
  [ -d "$parent" ] || continue
  mkdir -p "$target"
  link="$target/histfig"
  if [ -e "$link" ] || [ -L "$link" ]; then
    echo "exists: $link (left unchanged)"
  else
    ln -s "$SKILL_DIR" "$link"
    echo "linked: $link -> $SKILL_DIR"
  fi
done
