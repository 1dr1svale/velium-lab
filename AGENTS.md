# Reverse Engineering Lab

A self-contained environment for analyzing, decompiling, debugging and recompiling
binaries. Everything is in this folder (`Tools/`); nothing depends on tools installed
elsewhere on the machine. Host: Windows 10/11 x64.

## First-time setup ("Setup Velium")

The toolchain is **not shipped** with this folder: `Tools/` is empty until setup has run.
When the user says **"Setup Velium"**, **"setup the environment"**, "install the lab" or
anything equivalent — or when `Tools/` is empty and a task needs a tool — do this:

1. Run `bash Setup/setup.sh` from the lab folder. It downloads every tool from its official
   source (about 2 GB), unpacks it into `Tools/` and builds the Python environments. Nothing
   is installed outside this folder. It takes 10 to 30 minutes depending on the connection:
   tell the user so before starting, run it with a long timeout (or in the background), and
   do not interrupt it.
   - No `bash` on the machine: ask the user to install Git for Windows
     (`winget install --id Git.Git -e`), then run it again. Do not try to reimplement the
     script by hand.
2. Read the end of the output. It finishes with `SETUP DONE` or `SETUP INCOMPLETE` followed
   by the list of what failed. The full log is `Setup/setup.log`.
3. If it is incomplete, **run the same command again**: finished downloads and installed
   tools are skipped, so a second pass only retries what failed. If the same item fails
   twice, report it to the user with the exact line from the log instead of working around it.
4. When it says `SETUP DONE`, run `source ./env.sh && lab-doctor` and give the user the
   result: what works, what does not. Optional tools that failed do not block the lab.
5. Tell the user what is still theirs to do: start the lab with `lab.cmd`, and, only if they
   want the kernel-testing VM, follow `VM/README.md` (it needs a Windows ISO they provide).

`bash Setup/setup.sh --check` lists what is installed and what is missing without
downloading anything. Never download or install a tool by hand into `Tools/`: the versions
are pinned in `Setup/manifest.txt` and `Setup/extras.txt`.

## Response language

**Setting: `en`** — changing this single value (`fr` or `en`) switches the entire
conversation. Quick toggle: `lab-lang en` / `lab-lang fr` (`lab-lang` alone shows the
current value, `lab-lang toggle` flips it).

- `en`: answer in English, whatever the language of the tools, the code, the logs or the target.
- `fr`: answer in French, same rule.
- **Never switch language on your own**, in particular after a long series of tool calls or
  when the context is mostly technical English. No spontaneous switch to English, Chinese or
  any other language: only the user or this setting decides.
- Never translated, in both cases: code, identifiers, paths, symbol and function names,
  raw extracts from logs, disassembly and decompilation, tool output citations.
- If the user explicitly asks for another language for one turn, follow them for that turn,
  then revert to this setting.

## Before any command

The tools are on `PATH` only if opencode was started via `lab.cmd`. Check with
`lab-doctor`; if the command is not found, load the environment into the current shell:

- bash: `source ./env.sh`
- PowerShell: `. .\env.ps1`
- cmd: `call env.cmd`

The environment does not necessarily persist from one shell call to the next: on
"command not found", prefix with `source ./env.sh && …`. The MCP servers, on the other
hand, use absolute paths and work in all cases.

## Directory layout

| Path | Role |
|---|---|
| `Workspace/samples/` | binaries to analyze — **read-only**, work on copies |
| `Workspace/out/<name>/` | tool output: `triage/`, `ghidra/`, decompiled sources |
| `Workspace/ghidra-projects/` | Ghidra projects (analysis cache, reused) |
| `Projects/<target>/` | investigations: notes (`NOTES.md`), reconstructed sources (`src/`), dynamic scripts (`dyn/`); table of contents: `Projects/INDEX.md`; template: `Projects/_Template/` |
| `Reports/` | cross-project reports |
| `Resources/Examples/` | sample driver (`klabsample`) and resources |
| `Integrations/` | external integrations |
| `Setup/bin/`, `Setup/scripts/` | lab commands |
| `Tools/`, `Setup/` | toolchain and install scripts — do not modify |

## Lab commands (preferred entry points)

| Command | Effect |
|---|---|
| `lab-triage <f> [--deep]` | identity, compiler/packer, entropy, protections, imports, capabilities → `Workspace/out/<name>/triage/SUMMARY.md`. **Always first.** |
| `ghidra-export <f> [--only REGEX] [--no-decomp]` | headless Ghidra analysis → `Workspace/out/<name>/ghidra/`: one `.c` per function, `index.json` (callers/callees), `strings.txt`, `imports.txt`. Expect ~1 min per 100 KB, much more for a large binary. |
| `lab-doctor [--mcp]` | checks that every tool (and every MCP server) responds |
| `angr-python <script.py>` | Python from the angr environment (separate from the main Python) |
| `lab-uc login` | opens Chrome to sign in to UnknownCheats (session for the `unknowncheats` MCP server); also `login-persistent`, `import-cookies`, `test` |

After `ghidra-export`, search with grep inside `functions/` and read `index.json` before
opening an MCP session: it is faster and saves context.

## Tools by usage

| Usage | Tools |
|---|---|
| Identify | `diec` (compiler, packer; `-e` entropy, `-j` JSON), `capa` (capabilities), `floss` (obfuscated strings), `yr` (YARA-X), `rabin2` |
| Native — static | Ghidra 12.2 (`ghidra-export`, MCP `ghidra`), radare2 6.2 + r2ghidra (`r2`, `rabin2`, `radiff2`, `rafind2`, `rasm2`, MCP `radare2`) |
| .NET | `ilspycmd` (decompilation to a C# project), `dotnet` (SDK 10, recompilation), `dnfile` (Python) |
| Java / Android | `jadx`, `apktool`, `vineflower` |
| Unpacking / extraction | `upx -d`, `pyinstxtractor-ng`, binary-refinery (`emit`, `carve-pe`, `perc`, `xt`, `xor`…) |
| Dynamic | Frida 17 (`frida`, `frida-trace`, MCP `frida`), x64dbg + Scylla (GUI, MCP `x64dbg`), `lldb`, unicorn (emulation), angr 9.3 (symbolic) |
| Python (venv `re`) | pwntools, lief, capstone, keystone, unicorn, z3, pefile, pyelftools, dnfile, r2pipe, pyghidra, ropper, ROPgadget, construct, yara-x, x64dbg-automate |
| Compile | `clang` / `clang++` 23 (targets `x86_64-`, `i686-`, `aarch64-`, `armv7-w64-mingw32`; ELF objects with `--target=…-linux-gnu -c`), `ld.lld`, `nasm`, `cmake`, `ninja`, `dotnet build` |
| Inspect / compare objects | `llvm-objdump -d -M intel`, `llvm-readobj`, `llvm-nm`, `llvm-objcopy`, `llvm-pdbutil`, `objdiff-cli`, `radiff2` |

## MCP servers

| Server | What it does | Notes |
|---|---|---|
| `ghidra` | pyghidra-mcp: import a binary, decompile, search symbols / code / strings, xrefs, rename functions and variables | Slow first startup (JVM). Project in `Workspace/ghidra-projects/mcp`. An imported binary stays analyzed between sessions. |
| `radare2` | r2mcp: open a file, list functions / imports / strings, disassemble, decompile (r2ghidra), xrefs | Fast, ideal for a one-off question. |
| `frida` | list processes, attach, hooks and script sessions | Acts on real host processes. |
| `x64dbg` / `x32dbg` | debugger driven remotely: loading, breakpoints, stepping, memory, registers, modules (84 tools) | Server integrated into x64dbg (plugin): connected **only if x64dbg / x32dbg is open**. Ports 9094 (64-bit) and 9095 (32-bit), local listen. |
| `unknowncheats` | uc-mcp: UnknownCheats forum with the signed-in account — list, read, search (site + local FTS5 cache), open a page, download attachments into quarantine (`uc_*` tools) | Requires signing in with your own UC account (`lab-uc login`). Deliberately rate-limited (≥ 3 s per request); never bypass Cloudflare, re-request a sign-in when needed. Downloads are untrusted: never execute them on the host. |

### If x64dbg / x32dbg shows "failed"

The debugger is not running. Ask the user to start it, or start it yourself if the target
is confirmed safe: `Tools/x64dbg/release/x64/x64dbg.exe` (64-bit target) or
`Tools/x64dbg/release/x32/x32dbg.exe` (32-bit target). Pick the server matching the
target's architecture.

## Skills (load according to the pipeline)

`radare2-cli` · `dotnet-re` · `java-android-re` · `unpacking` · `dynamic-analysis` ·
`matching-recompilation` · `uc-research`

## Method

Work in this order, without skipping steps:

1. **Triage**: `lab-triage <file>` before any hypothesis (format, architecture, compiler,
   packer, capabilities, strings). Read the summary written to `Workspace/out/<name>/triage/`.
2. **Pick the pipeline** based on the triage: native (Ghidra + radare2), .NET (`ilspycmd`),
   Java/Android (`jadx`, `apktool`, `vineflower`), packaged Python (`pyinstxtractor-ng`),
   packed (unpack first — skill `unpacking`).
3. **Broad static, then targeted**: `ghidra-export <file>` produces a greppable tree
   (one `.c` per function + a JSON index). Search it with grep before opening an MCP
   session. Switch to the `ghidra` or `radare2` MCP for xrefs, renaming, types and
   interactive navigation.
4. **Dynamic only to settle a precise question** (a runtime value, a taken branch,
   decrypted data): Frida first, x64dbg if a real debugger is needed.
5. **Reconstruction**: rewrite clean C/C++/C#, compile with the lab toolchain, and verify
   against the original (`objdiff-cli`, behavior comparison) — skill `matching-recompilation`.

## Rules

1. **Proof before claims.** Every conclusion about a binary cites an address, an exported
   file or a tool output. Separate what is observed from what is inferred.
2. **Never run an unknown target on the host.** Static analysis and emulation by default;
   real execution (Frida, x64dbg, direct launch) only if the user has confirmed the binary
   is safe, or inside the KLab VM (section below).
3. **Originals stay intact.** Patches and unpacking happen on copies in `Workspace/out/`.
4. **Persistent notes.** Keep `Projects/<target>/NOTES.md` up to date (identified functions
   with addresses, structures, open hypotheses); re-read it at the start of a session.
5. **Be honest about limits.** If a tool fails, if the decompilation looks wrong, or if a
   protection exceeds what is possible here, say so instead of producing a plausible answer.

## What the lab does not include

- MSVC (`cl.exe`) and the Windows SDK: no byte-perfect matching on an MSVC binary, no
  Windows SDK headers beyond those of mingw-w64.
- Linux / macOS sysroot: ELF objects are compiled, Linux executables are not linked.
- IDA Pro, Binary Ninja (commercial).
- Recent Python decompiler, .NET deobfuscator (de4dot), Il2CppDumper, Android signing
  tools (`apksigner`, `zipalign`).

## KLab — kernel-testing VM (Hyper-V)

`VM/` contains a Windows 11 Enterprise Eval VM (ISO in `VM\Images\`), fully drivable from
the CLI — it is the test VM for kernel PoCs and fuzzing (BSODs acceptable, revert in
seconds).

| Command | Effect |
|---|---|
| `VM\setup.cmd` | 1st pass: enable Hyper-V (reboot required). 2nd: build the VM + `clean` checkpoint |
| `powershell -File VM\lab.ps1 doctor` | environment state (JSON) |
| `... lab.ps1 status` | VM / kd / recent crashes state |
| `... lab.ps1 revert` | back to the clean checkpoint — **do this before every test** |
| `... lab.ps1 exec -CodeB64 <b64>` | run PowerShell in the guest (admin, C:\Tests) |
| `... lab.ps1 kd <action>` | driven kernel debugging (kdbroker.py) |

The opencode tool `lab-vm.ts` (`.opencode\tool\`) exposes `vm`/`exec`/`files`/`driver`/
`cycle`/`crash`/`kd`/`screenshot` as native tools — reload opencode to activate them.
Config: `VM\lab.config.json`.

**Reminder**: any kernel PoC execution (vulnerable drivers, fuzzing) happens inside THIS
VM, never on the host.

If a task needs something missing, say so and suggest the addition instead of building
a workaround.