# Known limits

- **guard-on-failure**: a crashed or timed-out command guard lets commands run.
- **push-by-config**: the guard misses pushes that reach main only through git's settings.
- **unread-markers**: some ruff, mypy and pyright opt-outs need no Exceptions row.
- **blocked-final-review**: autopilot interrupted beside a blocked task can skip final review.
- **ci-main-name**: CI's push trigger and `coverage:diff` assume `main`.
