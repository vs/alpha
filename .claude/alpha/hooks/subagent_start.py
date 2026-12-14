from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _common


def main() -> None:
    if _common.python_problem():
        sys.exit(0)
    inp = _common.read_input()
    root = _common.project_root(inp)
    principles = _common.load_principles(root)
    if principles is None:
        sys.exit(0)
    agent, kind = inp.get("agent_id"), inp.get("agent_type")
    ledger = _common.newest_ledger(root)
    context = _common.context_text(root, principles)
    if ledger is not None:
        context = _common.run_rules(root, ledger) + "\n" + context
        if isinstance(agent, str) and agent and isinstance(kind, str) and kind:
            _common.agent_running(root, agent, kind)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SubagentStart",
                    "additionalContext": context,
                }
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
