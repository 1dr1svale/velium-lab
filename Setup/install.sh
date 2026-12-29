#!/usr/bin/env bash
# Reinstalle tout le lab a partir de zero (versions epinglees dans manifest.txt).
set -e
D="$(cd "$(dirname "$0")" && pwd)"; LAB="$(dirname "$D")"; TAR=/c/Windows/System32/tar.exe
bash "$D/download.sh"
mkdir -p "$LAB/Tools/uv" && "$TAR" -xf "$LAB/.dl/uv.zip" -C "$LAB/Tools/uv"
bash "$D/extract.sh"
cp -r "$LAB/.dl/x64dbg-mcp/x64/plugins" "$LAB/Tools/x64dbg/release/x64/"
cp -r "$LAB/.dl/x64dbg-mcp/x32/plugins" "$LAB/Tools/x64dbg/release/x32/"
bash "$D/python.sh"
. "$LAB/env.sh"
[ -f "$LAB/Tools/dotnet-tools/ilspycmd.cmd" ] || dotnet tool install ilspycmd --tool-path "$LAB/Tools/dotnet-tools"
echo "INSTALL DONE - verifier avec : lab-doctor"