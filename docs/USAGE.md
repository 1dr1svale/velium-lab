# Usage

```bash
velium analyze sample.exe            # Markdown report to stdout
velium analyze sample.exe --json     # full structured JSON
velium hash sample.exe               # SHA-256/MD5/size
velium strings sample.exe            # ASCII + UTF-16 strings
velium tools                         # detect Ghidra/radare2/frida/... (missing = reported, not fatal)
velium compare a.exe b.exe           # format/arch/sections/strings/imports diff
velium report sample.exe --out Reports --format md,json,html
velium report sample.exe --ai        # include AI role summaries (evidence-based)
velium ai sample.exe --role auditor  # architect|researcher|auditor|reporter
velium init --workspace Workspace
velium project my-target --workspace Workspace
velium history --workspace Workspace
```

Python API: `from velium.engine import analyze; result = analyze("sample.exe")` — returns hashes, format, architecture, sections, imports/exports, dependencies, strings, hints.
