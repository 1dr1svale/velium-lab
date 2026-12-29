# Velium Reverse Engineering Lab

Velium is an open-source, AI-powered Reverse Engineering Lab for binary analysis, decompilation, disassembly, debugging, program analysis, and software inspection — built around a modular toolchain with automated workflows, specialized AI agents, and extensible integrations.

## Velium Core (Python package)

A stdlib-only analysis engine lives in `src/velium/`:

```bash
pip install -e .
velium analyze sample.exe --json
velium tools        # detect Ghidra, radare2, Frida, angr, Unicorn, DIE, FLOSS, capa, YARA-X, UPX...
velium report sample.exe --out Reports --format md,json,html --ai
```

Features: PE/ELF/Mach-O/.NET parsing, SHA-256 hashing, sections/imports/exports/dependencies, ASCII+UTF-16 strings, packer/compiler hints, binary comparison, workspace/project management with history, evidence-based AI roles (architect/researcher/auditor/reporter), Markdown/JSON/HTML reporting. See `docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/INSTALLATION.md`, `docs/TOOLCHAIN.md`.

Tests: `PYTHONPATH=src python3 -m pytest tests/ -q` (15 tests, synthetic fixtures).

---

# Reverse Engineering Lab

A self-contained workstation for analyzing, decompiling, debugging and recompiling
binaries — driven by an AI agent (opencode).

Everything lives inside this folder: the downloaded toolchain (`Tools/`), lab scripts
(`Setup/`), investigation projects (`Projects/`), tool output and samples (`Workspace/`),
a Hyper-V kernel-testing VM (`VM/`), and external integrations (`Integrations/`).
Nothing depends on tools installed elsewhere on the machine.

Host: Windows 10/11 x64.

## Getting started

1. Put this folder anywhere you like (any path works — all configs use relative paths).
   **Run it from a path without spaces if you can.**
2. **First run — install the toolchain.** It is not shipped in this download: every tool is
   fetched on your machine from its official source, at pinned versions. Two ways:

   - **With your AI agent** (Claude Code, Codex, opencode): open it in this folder and say
     **"Setup Velium"**. It runs the setup, checks the result and tells you what happened.
   - **By hand**: double-click `setup.cmd`, or run `bash Setup/setup.sh`.

   Needs [Git for Windows](https://git-scm.com/download/win) (for bash), about 2 GB of
   downloads and 6 GB of free disk space; 10 to 30 minutes. Safe to re-run: what is already
   done is skipped. `bash Setup/setup.sh --check` shows what is installed.
3. Open a terminal in this folder and run `lab.cmd`
   (starts opencode with the whole toolchain on `PATH`).
4. Run `lab-doctor` to verify that every tool responds
   (`--mcp` also tests the MCP servers).

## Layout

| Path | Role |
|---|---|
| `AGENTS.md` | instructions for the agent (language, method, rules) |
| `lab.cmd` / `env.*` | opencode launcher + environment (`env.sh`, `env.ps1`, `env.cmd`) |
| `Setup/` | lab scripts, shims (`bin/`), setup scripts (`setup.sh`, `download.sh`, `extract.sh`, `python.sh`, `extras.sh`) and the pinned versions (`manifest.txt`, `extras.txt`) |
| `Tools/` | toolchain, empty until setup has run (Ghidra, radare2, DIE, x64dbg, LLVM-mingw, JDK, dotnet, python/uv…) |
| `Projects/` | investigations (one folder each); `INDEX.md` = table of contents; `_Template/` = template |
| `Workspace/` | scratch space: `samples/` (originals, read-only), `out/`, `ghidra-projects/` |
| `Reports/` | cross-project reports |
| `Resources/Examples/klabsample` | sample driver (validates the VM toolchain) |
| `VM/` | Windows 11 kernel-testing VM (KLab): `lab.ps1`, `Machines/`, `Images/`, `Artifacts/` |
| `Integrations/` | external integrations (`uc-mcp` = UnknownCheats MCP server) |
| `.opencode/` | opencode agents, commands, skills and tools |

## KLab VM

`VM\setup.cmd` builds the VM (first pass: enable Hyper-V → reboot; second pass:
NAT switch + build + `clean` checkpoint). Put a Windows 11 x64 ISO in `VM\Images\`
first — recommended: *Windows 11 Enterprise Evaluation* (free, 90 days).

Drive it with `powershell -File VM\lab.ps1 <command>` (JSON output) —
`status`, `doctor`, `revert`, `exec`, `kd`, `cycle`…
The opencode tool `lab-vm.ts` exposes all of it as native tools.

## UnknownCheats integration

The `uc-mcp` server (`Integrations/uc-mcp`) gives the agent access to the
UnknownCheats forum **with your own account**: `lab-uc login` opens Chrome, you sign
in, done. Nothing personal ships with this folder — no session, no cookies, no cache.

## Responsible use

Only analyze software you own or are authorized to analyze: research, education,
interoperability, preservation, CTF, authorized security testing.

The VM is intentionally weakened (test signing on, HVCI off, Defender off):
it is a lab machine only — never expose it to untrusted networks.