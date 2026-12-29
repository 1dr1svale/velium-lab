# Contributing to Velium

1. Work in a clone; keep changes focused and modular (`src/velium/` core is stdlib-only).
2. Add/extend tests under `tests/` using synthetic fixtures (`tests/fixtures.py`) — never commit real malware samples.
3. Run the suite: `PYTHONPATH=src python3 -m pytest tests/ -q` (or `pip install -e ".[dev]"`).
4. Update docs (`docs/`, `README.md`, `CHANGELOG.md`) to match implemented behavior — no placeholder features.
5. Security: never commit secrets, cookies, sessions, or machine-local config; treat all analyzed binaries as untrusted and never execute them in CI.
