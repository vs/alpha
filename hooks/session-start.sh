#!/bin/sh
# Claude Code runs this wherever a session starts, in alpha projects or not.
plugin="${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}"
root=$(git rev-parse --show-toplevel 2>/dev/null) || root=$(pwd)
[ -f "$root/.claude/alpha/project.json" ] || exit 0
python3 "$plugin/bin/alpha" session-start "$root" 2>/dev/null
exit 0
