# Velium Architecture

```
src/velium/
├── engine.py        Unified Analysis Engine — job orchestration, timeouts, structured results (static only, never executes targets)
├── binary_intel.py  Format/arch detection, PE/ELF/Mach-O/.NET parsing, sections, imports/exports, strings (ASCII+UTF-16), packer/compiler hints
├── hashing.py       Streaming SHA-256/MD5
├── tools.py         Tool Integration Manager — detection + version validation for Ghidra, radare2, x64dbg, Frida, angr, Unicorn, Detect It Easy, FLOSS, capa, YARA-X, UPX; safe subprocess (argv lists, timeouts, no shell)
├── workspace.py     Projects, per-project settings, inputs/outputs/reports layout, analysis history (JSONL)
├── advanced.py      Binary comparison, string xrefs, symbol tables, CFG-lite (full CFG via external disassemblers when installed)
├── ai.py            Provider-independent AI adapters (none / OpenAI-compatible HTTP) + 4 roles: architect, researcher, auditor, reporter. Evidence-only; never fabricates.
├── reporting.py     Markdown / JSON / HTML reports (file info, SHA-256, format, arch, tools, findings, warnings, timestamps)
├── config.py        JSON config + VELIUM_* env overrides (tool paths, dirs, timeouts, AI provider/model)
└── cli.py           `velium analyze|hash|strings|tools|compare|report|ai|init|project|history`
```

Design rules: core has **zero required dependencies** (stdlib only); external RE tools are detected at runtime and degrade gracefully when missing; inspected binaries are treated as untrusted data and never executed; every subprocess call is time-bounded.

Existing subsystems remain intact: `Setup/` provisioning + `lab-doctor`, `VM/` KLab, `Integrations/uc-mcp`, opencode agents/skills/commands.
