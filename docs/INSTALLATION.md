# Installation

## Core (Python package)
Requires Python ≥ 3.9. No third-party dependencies.

```bash
pip install -e .          # or: PYTHONPATH=src python3 -m velium ...
python3 -m velium --version
python3 -m velium tools   # see which external tools are detected
```

Configuration: copy `velium.json` and edit paths, or use env vars `VELIUM_TOOLS_DIR`, `VELIUM_WORKSPACE_DIR`, `VELIUM_AI_PROVIDER`, `VELIUM_AI_MODEL`, `VELIUM_TIMEOUT`, `VELIUM_AI_BASE_URL`, `VELIUM_AI_API_KEY`.

## Full lab toolchain (Windows host)
Follow the root `README.md`: run `setup.cmd` (or `bash Setup/setup.sh`) once — tools (Ghidra, radare2, JDK, DIE, capa, FLOSS, YARA-X, UPX, LLVM-MinGW, Python venvs…) are downloaded at pinned versions into `Tools/`. Verify with `lab-doctor`.
