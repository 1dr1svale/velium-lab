# Changelog

## 1.0.0 — 2026-12-29
- Added `src/velium/` core package: Unified Analysis Engine, Binary Intelligence (PE/ELF/Mach-O/.NET, sections, imports/exports, strings, hints), SHA-256 hashing, Tool Integration Manager (Ghidra, radare2, x64dbg, Frida, angr, Unicorn, DIE, FLOSS, capa, YARA-X, UPX detection), Analysis Workspace, advanced analysis (compare/xrefs/symbols/CFG-lite), provider-independent AI roles (architect/researcher/auditor/reporter), Markdown/JSON/HTML reporting, CLI (`velium analyze|hash|strings|tools|compare|report|ai|init|project|history`), JSON config + `VELIUM_*` env overrides.
- Added test suite (`tests/test_velium.py`, synthetic PE/ELF/Mach-O fixtures) — 15 tests.
- Added docs: `docs/AUDIT_REPORT.md`, `docs/ARCHITECTURE.md`, `docs/INSTALLATION.md`, `docs/USAGE.md`, `docs/TOOLCHAIN.md`, `docs/FINAL_VERIFICATION_REPORT.md`, `CONTRIBUTING.md`, `SECURITY.md`.
- Preserved existing Setup/VM/Integrations/opencode functionality unchanged. No Palace branding found or introduced.
