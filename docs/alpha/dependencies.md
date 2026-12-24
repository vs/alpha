# Dependencies

## Policy

- Every new direct dependency gets a row below, with the reason; the Stop hook checks.
- Lockfiles pin every version; only the package manager changes them.
- Dependabot opens weekly update pull requests, per component and for the CI actions.

## Log

| Dependency | Component | Why | Added |
|---|---|---|---|
| deptry | alpha | Structure check. | 2026-11-16 |
| pyright | alpha | Strict type checking. | 2026-11-16 |
| pytest | alpha | Test runner. | 2026-11-16 |
| pytest-xdist | alpha | Runs the suite in four workers. | 2026-11-16 |
| pyyaml | alpha | Tests parse the YAML alpha writes. | 2026-11-16 |
| ruff | alpha | Linting and formatting. | 2026-11-16 |
| types-pyyaml | alpha | Type stubs for pyyaml. | 2026-11-16 |
