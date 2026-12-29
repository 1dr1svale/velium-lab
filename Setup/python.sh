#!/usr/bin/env bash
# Python isolé (uv) + environnements : re (analyse), angr, mcp-ghidra, mcp-frida, mcp-uc
LAB="$(cd "$(dirname "$0")/.." && pwd)"
export UV_PYTHON_INSTALL_DIR="$LAB/Tools/python" UV_CACHE_DIR="$LAB/.dl/uv-cache" UV_PYTHON_PREFERENCE=only-managed UV_LINK_MODE=copy
UV="$LAB/Tools/uv/uv.exe"
set -x
"$UV" python install 3.13 || exit 1
mkdir -p "$LAB/Tools/venvs"
"$UV" venv --python 3.13 "$LAB/Tools/venvs/re"
"$UV" pip install --python "$LAB/Tools/venvs/re/Scripts/python.exe" \
  pwntools frida-tools frida lief capstone unicorn keystone-engine z3-solver \
  pefile dnfile pyelftools ropper r2pipe binary-refinery pyinstxtractor-ng \
  x64dbg-automate pyghidra construct yara-x ipython rich mcp 'bitstring<5' || echo "RE_VENV_FAIL"
"$UV" venv --python 3.13 "$LAB/Tools/venvs/mcp-ghidra"
"$UV" pip install --python "$LAB/Tools/venvs/mcp-ghidra/Scripts/python.exe" pyghidra-mcp || echo "MCP_GHIDRA_FAIL"
"$UV" venv --python 3.13 "$LAB/Tools/venvs/mcp-frida"
"$UV" pip install --python "$LAB/Tools/venvs/mcp-frida/Scripts/python.exe" frida-mcp 'mcp<2' || echo "MCP_FRIDA_FAIL"
"$UV" venv --python 3.13 "$LAB/Tools/venvs/mcp-uc"
"$UV" pip install --python "$LAB/Tools/venvs/mcp-uc/Scripts/python.exe" -r "$LAB/Integrations/uc-mcp/requirements.txt" || echo "MCP_UC_FAIL"
# angr : environnement séparé. angr 10 plante dans son solveur natif sous Windows (constaté le 2026-11-09),
# et angr 9.3 exige bitstring<5 et pycparser==3.0, incompatibles avec le reste.
"$UV" python install 3.12
"$UV" venv --python 3.12 "$LAB/Tools/venvs/angr"
"$UV" pip install --python "$LAB/Tools/venvs/angr/Scripts/python.exe" 'angr<10' 'bitstring<5' 'pycparser==3.0' lief ipython || echo "ANGR_FAIL"
set +x
echo "PYTHON DONE"