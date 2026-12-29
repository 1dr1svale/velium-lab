#!/usr/bin/env bash
# Velium — first-time setup. Downloads and installs the whole toolchain into Tools/.
#
#   bash Setup/setup.sh            full install (safe to re-run: finished steps are skipped)
#   bash Setup/setup.sh --check    only report what is installed and what is missing
#
# Nothing is installed outside this folder. Every tool comes from its official source, at the
# versions pinned in Setup/manifest.txt and Setup/extras.txt. Needs about 2 GB of downloads and
# 6 GB of free disk space. A full log is written to Setup/setup.log.
D="$(cd "$(dirname "$0")" && pwd)"; LAB="$(dirname "$D")"; T="$LAB/Tools"; DL="$LAB/.dl"
TAR=/c/Windows/System32/tar.exe
LOG="$D/setup.log"
MODE="${1:-install}"

FAILED=()   # required steps that failed
WARNED=()   # optional steps that failed
say()  { printf '\n== %s\n' "$*"; }
ok()   { printf '   ok    %s\n' "$*"; }
bad()  { printf '   FAIL  %s\n' "$*"; FAILED+=("$*"); }
warn() { printf '   warn  %s\n' "$*"; WARNED+=("$*"); }

# What a complete install looks like: one file per tool. Used by --check and by the final report.
REQUIRED="
uv|uv/uv.exe
jdk|jdk/bin/java.exe
ghidra|ghidra/support/analyzeHeadless.bat
radare2|radare2/bin/radare2.exe
r2mcp|radare2/bin/r2mcp.exe
jadx|jadx/bin/jadx.bat
apktool|java-tools/apktool.jar
vineflower|java-tools/vineflower.jar
die|die/diec.exe
capa|capa/capa.exe
floss|floss/floss.exe
yara-x|yara-x/yr.exe
llvm-mingw|llvm-mingw/bin/clang.exe
cmake|cmake/bin/cmake.exe
ninja|ninja/ninja.exe
nasm|nasm/nasm.exe
upx|upx/upx.exe
objdiff|objdiff/objdiff-cli.exe
x64dbg|x64dbg/release/x64/x64dbg.exe
dotnet|dotnet/dotnet.exe
python env (re)|venvs/re/Scripts/python.exe
python env (angr)|venvs/angr/Scripts/python.exe
ghidra MCP|venvs/mcp-ghidra/Scripts/pyghidra-mcp.exe
frida MCP|venvs/mcp-frida/Scripts/frida-mcp.exe
UnknownCheats MCP|venvs/mcp-uc/Scripts/python.exe
"
OPTIONAL="
ilspycmd|dotnet-tools/ilspycmd.cmd
node|node/node.exe
rea|rea/node_modules/rea-agents/package.json
rizin|rizin/bin/rizin.exe
jadx-mcp|jadx-mcp/jadx-headless-mcp.jar
imhex|imhex/imhex.exe
dnspy|dnspy/dnSpy.exe
frida-server|frida-server/frida-server.exe
sysinternals|sysinternals/Procmon64.exe
"

report() { # prints the state of every tool; returns 1 if a required one is missing
  local missing=0 name path
  say "Installed tools"
  while IFS='|' read -r name path; do
    [ -n "$name" ] || continue
    if [ -e "$T/$path" ]; then ok "$name"; else printf '   MISSING  %s\n' "$name"; missing=1; fi
  done <<EOF
$REQUIRED
EOF
  while IFS='|' read -r name path; do
    [ -n "$name" ] || continue
    if [ -e "$T/$path" ]; then ok "$name (optional)"; else printf '   missing  %s (optional)\n' "$name"; fi
  done <<EOF
$OPTIONAL
EOF
  return $missing
}

if [ "$MODE" = "--check" ]; then
  report && { echo; echo "SETUP CHECK: complete"; exit 0; }
  echo; echo "SETUP CHECK: incomplete - run: bash Setup/setup.sh"; exit 1
fi

main() {
  echo "Velium setup - $(date '+%Y-%m-%d %H:%M') - $LAB"

  say "1/6 Prerequisites"
  command -v curl >/dev/null 2>&1 && ok "curl" || bad "curl not found (install Git for Windows, it ships curl)"
  [ -x "$TAR" ] && ok "tar ($TAR)" || bad "Windows tar.exe not found (needs Windows 10 1803 or later)"
  case "$LAB" in *" "*) warn "the folder path contains a space: move the folder to a path without spaces if a tool misbehaves";; esac
  free_gb=$(df -Pk "$LAB" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
  if [ -n "$free_gb" ] && [ "$free_gb" -lt 6 ]; then bad "only ${free_gb} GB free on this drive, 6 GB needed"; else ok "disk space (${free_gb:-?} GB free)"; fi
  if [ ${#FAILED[@]} -gt 0 ]; then return 1; fi

  say "2/6 Downloading the toolchain (about 2 GB, resumes if interrupted)"
  bash "$D/download.sh" | grep -v '^skip ' || true
  while IFS='|' read -r name url; do
    [ -f "$DL/$name.ok" ] || bad "download $name"
  done < <(grep -v '^#' "$D/manifest.txt" | grep '|')

  say "3/6 Unpacking"
  mkdir -p "$T/uv"
  [ -f "$T/uv/uv.exe" ] || "$TAR" -xf "$DL/uv.zip" -C "$T/uv" || bad "unpack uv"
  bash "$D/extract.sh" | grep -v '^skip ' || true
  if [ -d "$DL/x64dbg-mcp/x64/plugins" ] && [ -d "$T/x64dbg/release" ]; then
    cp -r "$DL/x64dbg-mcp/x64/plugins" "$T/x64dbg/release/x64/" && cp -r "$DL/x64dbg-mcp/x32/plugins" "$T/x64dbg/release/x32/" \
      && ok "x64dbg MCP plugin" || warn "x64dbg MCP plugin"
  fi

  say "4/6 Python environments (a few minutes)"
  if [ -f "$T/venvs/re/Scripts/python.exe" ] && [ -f "$T/venvs/angr/Scripts/python.exe" ] \
     && [ -f "$T/venvs/mcp-ghidra/Scripts/pyghidra-mcp.exe" ] && [ -f "$T/venvs/mcp-frida/Scripts/frida-mcp.exe" ] \
     && [ -f "$T/venvs/mcp-uc/Scripts/python.exe" ]; then
    ok "already built"
  else
    bash "$D/python.sh" > "$D/python.log" 2>&1
    grep -E '_FAIL$' "$D/python.log" | while read -r f; do echo "   FAIL  $f (see Setup/python.log)"; done
    grep -qE '_FAIL$' "$D/python.log" && bad "python packages (see Setup/python.log)" || ok "python environments"
  fi

  say "5/6 .NET decompiler and extra tools"
  if [ -f "$T/dotnet/dotnet.exe" ]; then
    # shellcheck disable=SC1091
    export DOTNET_ROOT="$T/dotnet" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
    # The lab calls ilspycmd through a small .cmd with a RELATIVE path: the .exe shim that
    # `dotnet tool install` creates embeds an absolute path and breaks when the folder moves.
    if [ ! -f "$T/dotnet-tools/ilspycmd.cmd" ]; then
      "$T/dotnet/dotnet.exe" tool install ilspycmd --version 11.2.0.10050 --tool-path "$T/dotnet-tools" > "$DL/ilspycmd-install.log" 2>&1
      exe="$(cd "$T/dotnet-tools" 2>/dev/null && find .store -name ilspycmd.exe 2>/dev/null | head -n 1)"
      if [ -n "$exe" ]; then
        printf '@echo off\r\n"%%~dp0%s" %%*\r\n' "$(printf '%s' "${exe#./}" | sed 's#/#\\#g')" > "$T/dotnet-tools/ilspycmd.cmd"
      fi
    fi
    [ -f "$T/dotnet-tools/ilspycmd.cmd" ] && ok "ilspycmd" || warn "ilspycmd (.NET decompiler CLI, see .dl/ilspycmd-install.log)"
  fi
  bash "$D/extras.sh"
  while read -r line; do [ -n "$line" ] && WARNED+=("$line"); done < <(cat "$DL/extras.failed" 2>/dev/null)

  say "6/6 Verification"
  report || true
  while IFS='|' read -r name path; do
    [ -n "$name" ] || continue
    [ -e "$T/$path" ] || FAILED+=("missing after install: $name")
  done <<EOF
$REQUIRED
EOF

  echo
  if [ ${#FAILED[@]} -eq 0 ]; then
    echo "SETUP DONE - Velium is ready."
    [ ${#WARNED[@]} -gt 0 ] && { echo "Optional items that did not install:"; printf '  - %s\n' "${WARNED[@]}"; }
    echo "Next: run 'lab-doctor' (after 'source ./env.sh') to test every tool, or start with lab.cmd."
    return 0
  fi
  echo "SETUP INCOMPLETE - these steps failed:"
  printf '  - %s\n' "${FAILED[@]}" | awk '!seen[$0]++'
  [ ${#WARNED[@]} -gt 0 ] && { echo "Optional items that did not install:"; printf '  - %s\n' "${WARNED[@]}"; }
  echo "Re-run 'bash Setup/setup.sh': finished downloads and installed tools are skipped."
  return 1
}

main 2>&1 | tee "$LOG"
exit "${PIPESTATUS[0]}"
