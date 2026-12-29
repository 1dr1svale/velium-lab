#!/usr/bin/env bash
# Extrait les archives de .dl/ vers Tools/ (idempotent : saute ce qui existe).
LAB="$(cd "$(dirname "$0")/.." && pwd)"; DL="$LAB/.dl"; T="$LAB/Tools"
TAR=/c/Windows/System32/tar.exe
x() { # x <archive> <dest> [strip]
  local a="$DL/$1" d="$T/$2" s="${3:-0}"
  [ -f "$a.ok" ] || { echo "MISSING $1"; return 1; }
  [ -d "$d" ] && [ -n "$(ls -A "$d" 2>/dev/null)" ] && { echo "skip $2"; return 0; }
  mkdir -p "$d" && "$TAR" -xf "$a" -C "$d" --strip-components "$s" && echo "ok   $2" || echo "FAIL $2"
}
x jdk.zip jdk 1
x ghidra.zip ghidra 1
x radare2.zip radare2 1
x jadx.zip jadx 0
x die.zip die 0
x capa.zip capa 0
x floss.zip floss 0
x yara-x.zip yara-x 0
x llvm-mingw.zip llvm-mingw 1
x cmake.zip cmake 1
x ninja.zip ninja 0
x upx.zip upx 1
x x64dbg.zip x64dbg 0
x nasm.zip nasm 1
x dotnet-sdk.zip dotnet 0
[ -f "$T/radare2/bin/r2mcp.exe" ] || "$TAR" -xf "$DL/r2mcp.zip" -C "$T/radare2/bin"
# r2ghidra : plugin dans le dossier plugins de radare2 + sleigh
if [ -d "$T/radare2" ]; then
  mkdir -p "$T/radare2/lib/plugins" "$T/radare2/share/r2ghidra_sleigh"
  "$TAR" -xf "$DL/r2ghidra.zip" -C "$T/radare2/lib/plugins" && echo "ok   r2ghidra plugin"
  [ -n "$(ls -A "$T/radare2/share/r2ghidra_sleigh")" ] || "$TAR" -xf "$DL/r2ghidra_sleigh.zip" -C "$T/radare2/share/r2ghidra_sleigh" --strip-components 1 && echo "ok   r2ghidra sleigh"
fi
mkdir -p "$T/java-tools" "$T/objdiff"
[ -f "$DL/apktool.jar.ok" ] && cp -u "$DL/apktool.jar" "$T/java-tools/apktool.jar"
[ -f "$DL/vineflower.jar.ok" ] && cp -u "$DL/vineflower.jar" "$T/java-tools/vineflower.jar"
[ -f "$DL/objdiff-cli.exe.ok" ] && cp -u "$DL/objdiff-cli.exe" "$T/objdiff/objdiff-cli.exe"
# plugin MCP x64dbg : fusionné dans la racine x64dbg (release/)
if [ -f "$DL/x64dbg-mcp.zip.ok" ] && [ -d "$T/x64dbg" ]; then mkdir -p "$DL/x64dbg-mcp" && "$TAR" -xf "$DL/x64dbg-mcp.zip" -C "$DL/x64dbg-mcp" && echo "ok   x64dbg-mcp (staging)"; fi
echo "EXTRACT DONE"
