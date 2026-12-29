# Environnement du lab RE — à sourcer :  source ./env.sh
# Ne dépend d'aucun outil installé ailleurs sur la machine.
LAB_HOME="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
export LAB_HOME
T="$LAB_HOME/Tools"
export JAVA_HOME="$T/jdk"
export GHIDRA_INSTALL_DIR="$T/ghidra"
export SLEIGHHOME="$T/radare2/share/r2ghidra_sleigh"
export DOTNET_ROOT="$T/dotnet" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
export VIRTUAL_ENV="$T/venvs/re"
export UV_PYTHON_INSTALL_DIR="$T/python" UV_CACHE_DIR="$LAB_HOME/.dl/uv-cache" UV_PYTHON_PREFERENCE=only-managed
export PYTHONUTF8=1
PATH="$LAB_HOME/Setup/bin:$T/venvs/re/Scripts:$T/jdk/bin:$T/ghidra/support:$T/radare2/bin:$T/jadx/bin:$T/die:$T/capa:$T/floss:$T/yara-x:$T/llvm-mingw/bin:$T/cmake/bin:$T/ninja:$T/nasm:$T/upx:$T/objdiff:$T/dotnet:$T/dotnet-tools:$T/uv:$PATH"
export PATH
unset T
# Jetons MCP de x64dbg / x32dbg (relus dans la config du plugin)
eval "$("$LAB_HOME/Tools/venvs/re/Scripts/python.exe" "$LAB_HOME/Setup/scripts/dbg_tokens.py" sh)"
