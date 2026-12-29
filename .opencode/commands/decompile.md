---
description: Decompiles a binary into a greppable source tree and maps it out
agent: reverse
---
Decompile `$ARGUMENTS`.

1. If `Workspace/out/<name>/triage/SUMMARY.md` does not exist, run `lab-triage` first.
2. Depending on the pipeline: `ghidra-export` (native), `ilspycmd -p -o Workspace/out/<name>/src` (.NET), `jadx -d Workspace/out/<name>/jadx --show-bad-code` (APK/JAR). If the binary is packed, unpack first (skill `unpacking`).
3. Map it out: entry point, the real main function, modules or function groups by role, strings and imports that serve as anchors.
4. Write this map into `Projects/<name>/NOTES.md` with the addresses.

Do not run the target.