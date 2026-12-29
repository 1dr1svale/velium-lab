# Toolchain

Velium core works without any external tool installed. When present, tools are auto-detected (`velium tools`) with version reporting; set explicit paths via `velium.json` → `tool_paths` or `VELIUM_TOOLS_DIR`.

| Tool | Role | Detected as |
|---|---|---|
| Ghidra | Decompiler (headless) | `ghidra` |
| radare2 | Disassembler / scriptable analysis | `radare2` / `r2` |
| x64dbg | Debugger (GUI) | `x64dbg` |
| Frida | Dynamic instrumentation | `frida` |
| angr | Symbolic execution | `angr` |
| Unicorn | CPU emulation | `unicorn` |
| Detect It Easy | Compiler/packer detection | `diec` / `die` |
| FLOSS | Obfuscated strings | `floss` |
| capa | Capability detection | `capa` |
| YARA-X | Rules | `yara-x` / `yr` |
| UPX | Packer/unpacker | `upx` |
| Python | Analysis runtime | `python3` / `python` |

Full provisioning (Windows): `Setup/setup.sh` / `setup.cmd` downloads pinned versions into `Tools/`; verify with `lab-doctor` (`Setup/scripts/doctor.py`).
