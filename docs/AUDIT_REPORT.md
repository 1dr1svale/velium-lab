# Velium — Repository Audit Report

**Repository:** https://github.com/1dr1svale/velium-lab (branch `master`, PUBLIC, MIT)
**Date:** 2026-12-29
**Auditor workflow:** Sandbox-first — inspected clone, no GitHub writes during audit.

## 1. Directory structure (pre-upgrade, excluding `.opencode/node_modules` and `.git`)

| Path | Role |
|---|---|
| `Setup/` | Lab setup: `setup.sh`, `download.sh`, `extract.sh`, `python.sh`, `extras.sh`, pinned `manifest.txt`/`extras.txt`, shims in `bin/` (r2, lab-doctor, lab-triage, lab-lang, lab-uc, ghidra-export, apktool, ilspycmd, vineflower, angr-python + `.cmd` variants), Python helpers in `scripts/` (doctor, triage, lang, mcp_check, ghidra_export, dbg_tokens) |
| `VM/` | Windows 11 kernel-testing VM (KLab): `lab.ps1`, `lab.cmd`, `lab.config.json`, `scripts/` (build-vm, host-setup, sign-driver, kdbroker.py, guest provisioning), `.opencode/` commands/tools |
| `Integrations/uc-mcp/` | UnknownCheats MCP server: `server.py`, `uc_client.py`, `uc_parse.py`, login scripts, `tests/` with HTML fixtures + `test_parse.py` |
| `Projects/` | Investigations area: `INDEX.md`, `_Template/` skeleton |
| `Workspace/` | Scratch space (`samples/`, `out/`, `ghidra-projects/` — empty placeholders) |
| `Resources/` | `Documentation/README.md`, `Examples/klabsample/` (C driver sample + build/test ps1) |
| `Tools/` | Toolchain placeholder (`README.md` only; actual tools downloaded by Setup) |
| `Reports/` | Cross-project reports (empty) |
| `.opencode/` | opencode config: `agents/` (decomp, dynamic, rebuild, reverse), `commands/` (decompile, rebuild, triage), `skills/` (7 RE skills), `tool/lab-vm.ts`, `package.json` — plus a full `node_modules/` tree (2,480 files) committed in the zip upload |
| `.agents/`, `.claude/` | Mirrored skill sets + `.claude/settings.local.json` |
| Root | `README.md`, `AGENTS.md`, `CLAUDE.md`, `env.sh/.ps1/.cmd`, `lab.cmd`, `setup.cmd`, `opencode.json`, `.mcp.json`, `.codex/config.toml`, `LICENSE` (MIT) |

**Totals:** 2,611 files tracked (incl. `LICENSE`); ~130 files / 1.6 MB excluding `.opencode/node_modules` (35 MB incl. node_modules).

## 2. Languages & frameworks

- **Python** (14 `.py`): Setup scripts, VM `kdbroker.py`, uc-mcp server/client/parser.
- **Shell/batch/PowerShell** (7 `.sh`, 16 `.cmd`, 9 `.ps1`): Windows-first lab automation (`env.*`, `lab.cmd`, VM scripts).
- **TypeScript** (2): opencode tool `lab-vm.ts` (+ VM copy).
- **Markdown** (44): agent instructions, skills, commands, docs.
- **C** (1): `klabsample.c` driver sample. JSON/TOML/XML config throughout.
- No `pyproject.toml`/`setup.py`/requirements at repo root pre-upgrade (only `Integrations/uc-mcp/requirements.txt`).

## 3. Existing functionality

- Full toolchain provisioning via `Setup/` (pinned downloads, `lab-doctor` verification incl. `--mcp`).
- opencode agent workflows (reverse/decomp/dynamic/rebuild agents + triage/decompile/rebuild commands).
- Hyper-V KLab VM lifecycle (`lab.ps1`: status/doctor/revert/exec/kd/cycle).
- UnknownCheats MCP integration with existing parser tests (`Integrations/uc-mcp/tests/test_parse.py`, 3 tests, HTML fixtures).
- Mirrored agent skills under `.opencode/skills`, `.claude/skills`, `.agents/skills`.

## 4. Dependencies & versions

- Pinned in `Setup/manifest.txt` + `Setup/extras.txt` (downloaded at setup time, not vendored).
- `.opencode/package.json` / `package-lock.json` for opencode plugins; `node_modules` vendored in repo (see §7).

## 5. Incomplete / duplicated / broken

- **No unified Python analysis library:** binary intelligence lived only in ad-hoc scripts (`triage.py`, `doctor.py`) and external tools; no importable package, no CLI for hash/format/strings/report.
- **Duplication:** skills mirrored in 3 trees; `lab-vm.ts` duplicated under `VM/.opencode/tool/`.
- **No root test suite / CI:** only uc-mcp parser tests exist; nothing runs them automatically.
- **Missing docs:** no `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/ARCHITECTURE.md` etc.
- **Windows-centric:** `env.cmd/.ps1`, `cmd /c` shims; Linux/macOS path (`env.sh`) exists but tool detection assumed Windows paths in places.
- **Vendored `node_modules`** (2,480 files) committed — bloats clones; `.gitignore` files were removed from the repo at owner request (2026-12-29), so nothing prevents re-adding build output.

## 6. Palace branding

Searched case-insensitively for `palace` across all non-`node_modules` files: **zero references**. No Palace/PalaceHub/Palace-Lab remnants exist; Velium branding already consistent. Third-party attributions (UnknownCheats, Ghidra, radare2, etc.) preserved.

## 7. Security observations (pre-upgrade)

- `.claude/settings.local.json` and `.mcp.json` are tracked (local config); `.mcp.json` contains only relative paths/env names — no secrets found (scan for token/private-key patterns: clean).
- `Integrations/uc-mcp/` handles forum login cookies at runtime (`login*.py`, `import_cookies.py`) — data dir is runtime-generated; ensure it stays untracked in future work.
- Setup downloads tools at pinned versions — integrity verification depends on upstream HTTPS + manifest pins (no SHA-256 pin verification in scripts pre-upgrade).

## 8. Upgrade plan executed

New stdlib-only Python package `src/velium/` (engine, binary intelligence, tool manager, workspace, advanced analysis, AI roles, reporting, CLI) + test suite + docs — see `docs/ARCHITECTURE.md` and `docs/FINAL_VERIFICATION_REPORT.md`. Existing Setup/VM/Integrations functionality preserved untouched.
