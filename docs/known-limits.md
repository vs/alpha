# Known limits

- **guard-on-failure**: a command guard that crashes or times out lets commands run.
- **push-by-config**: the guard misses pushes that reach main only through git's settings.
- **unread-markers**: some ruff, mypy and pyright opt-outs need no Exceptions row.
- **blocked-final-review**: autopilot can lose its final review beside a blocked task.
- **ci-main-name**: CI and coverage assume `main`.
