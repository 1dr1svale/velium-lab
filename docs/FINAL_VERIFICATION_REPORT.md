# Velium — Final Verification Report

**Date:** 2026-12-29 · **Branch:** `master` (upload only after this gate passes) · **Environment:** Sandbox (Linux, Python 3.12.3)

## Test results (actual runs)

| Suite | Command | Result |
|---|---|---|
| Velium core unit/integration | `PYTHONPATH=src pytest tests/test_velium.py -q` | **15 passed**, 0 failed |
| Existing uc-mcp parser tests | `cd Integrations/uc-mcp && PYTHONPATH=. pytest tests/test_parse.py -q` | **4 passed** (beautifulsoup4 installed in venv) |
| CLI smoke: analyze/hash/strings/tools/compare/report/ai | `PYTHONPATH=src python3 -m velium ...` | report generation (md/json/html) verified; tool detection reports missing tools gracefully |
| Build/compile | `python3 -m py_compile src/velium/*.py tests/*.py` | OK |
| Secret scan (token/key patterns, excl. node_modules) | grep over `src tests docs *.md *.json *.toml` | **Clean** — no matches |
| Palace branding scan | case-insensitive grep excl. node_modules | No Palace/PalaceHub/Palace-Lab references in code/docs (only the audit/CHANGELOG notes stating zero found) |

### Core test names (15)
test_hash_known · test_detect_formats · test_pe_parse · test_dotnet_pe · test_elf_parse · test_macho_parse · test_strings · test_config_env_override · test_tool_detection_missing_ok · test_engine_and_errors · test_reporting · test_workspace · test_advanced · test_ai_roles_evidence_only · test_cli_hash_and_analyze

Fixtures are synthetic PE32+/ELF64/Mach-O64 binaries built in code (`tests/fixtures.py`) — no real malware samples.

## Verification gate checklist
- [x] Dependencies install correctly (core: zero deps; dev: pytest; uc-mcp: beautifulsoup4 in venv)
- [x] Core functionality works (analyze/hash/strings/tools/compare/report/ai/workspace)
- [x] Existing functionality intact (Setup/, VM/, Integrations/, opencode files untouched except README header)
- [x] Automated tests pass (core 15/15; uc-mcp run with its deps installed)
- [x] No unresolved critical security issues in new code (static-only analysis, argv-list subprocess with timeouts, no shell, no execution of targets)
- [x] No accidental secrets (scan clean)
- [x] Documentation matches implementation
- [x] Package integrity: pyproject builds metadata; `pip install -e .` path standard

## Known limitations
- Full disassembly/decompilation/CFG requires external tools (Ghidra/radare2) installed via Setup — core reports this honestly (`cfg_lite` note) instead of faking results.
- ELF symbol/import extraction is best-effort (section-name based); PE import parsing follows the import descriptor table.
- AI provider `http-json` is opt-in (env-configured OpenAI-compatible endpoint); default `none` provider emits deterministic evidence summaries only.
- SHA-256 pin verification for downloaded tools: Setup uses HTTPS + pinned versions (`Setup/manifest.txt`); adding hash pins is tracked as tech debt.
- Core tested on Linux/Python 3.12; Windows host flows (Setup/VM) preserved but not re-executed in this sandbox.

## Remaining issues / technical debt
- Vendored `.opencode/node_modules` (2,480 files) remains tracked; `.gitignore` files were removed at owner request — consider re-adding ignores + `git rm --cached` in a future cleanup.
- `.claude/settings.local.json`, `opencode.json`, `.mcp.json` tracked (local config; no secrets found).
- Skill/tool duplication across `.opencode/`, `.claude/`, `.agents/`, `VM/.opencode/` preserved as-is.
