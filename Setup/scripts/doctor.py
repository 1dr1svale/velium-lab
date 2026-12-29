"""Vérifie que chaque outil du lab répond. Usage : lab-doctor [--mcp]

--mcp : démarre aussi chaque serveur MCP local et compte ses outils (≈ 1 min, Ghidra lance une JVM).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

LAB = Path(os.environ.get("LAB_HOME") or Path(__file__).resolve().parent.parent)
T = LAB / "Tools"

# (nom, commande, rôle)
CHECKS: list[tuple[str, list[str], str]] = [
    ("ghidra", ["cmd", "/c", str(T / "ghidra/support/analyzeHeadless.bat")], "décompilateur (headless : ghidra-export, MCP ghidra)"),
    ("java", ["java", "-version"], "JDK 21 (Ghidra, jadx, apktool, vineflower)"),
    ("radare2", ["radare2", "-v"], "désassembleur / analyse scriptable"),
    ("r2ghidra", ["radare2", "-q", "-c", "Lc~r2ghidra", "--"], "décompilateur Ghidra dans r2 (pdg)"),
    ("r2mcp", ["r2mcp", "-v"], "serveur MCP radare2"),
    ("diec", ["diec", "--version"], "détection compilateur / packer"),
    ("capa", ["capa", "--version"], "capacités du binaire"),
    ("floss", ["floss", "--version"], "chaînes obfusquées"),
    ("yr", ["yr", "--version"], "YARA-X"),
    ("upx", ["upx", "--version"], "packer / dépacker UPX"),
    ("jadx", ["cmd", "/c", "jadx", "--version"], "décompilateur Android / Java"),
    ("apktool", ["java", "-jar", str(T / "java-tools/apktool.jar"), "--version"], "ressources et smali APK"),
    ("vineflower", ["java", "-jar", str(T / "java-tools/vineflower.jar"), "--version"], "décompilateur Java"),
    ("dotnet", ["dotnet", "--version"], "SDK .NET (recompilation C#)"),
    ("ilspycmd", ["cmd", "/c", str(T / "dotnet-tools/ilspycmd.cmd"), "--version"], "décompilateur .NET"),
    ("clang", ["clang", "--version"], "compilateur C/C++ (PE x86/x64/ARM, objets ELF)"),
    ("lld", ["ld.lld.exe", "--version"], "éditeur de liens"),
    ("lldb", ["lldb", "--version"], "débogueur LLVM"),
    ("llvm-objdump", ["llvm-objdump", "--version"], "désassemblage d'objets"),
    ("nasm", ["nasm", "-v"], "assembleur x86"),
    ("cmake", ["cmake", "--version"], "système de build"),
    ("ninja", ["ninja", "--version"], "système de build"),
    ("objdiff-cli", ["objdiff-cli", "--version"], "diff d'objets (matching)"),
    ("python", [str(T / "venvs/re/Scripts/python.exe"), "-c",
                "import pwn,frida,lief,capstone,unicorn,keystone,z3,pefile,dnfile,r2pipe,refinery,pyghidra,yara_x;print('ok')"],
     "venv d'analyse (pwntools, frida, lief, capstone, unicorn, keystone, z3, refinery, pyghidra…)"),
    ("angr", [str(T / "venvs/angr/Scripts/python.exe"), "-c", "import angr;print(angr.__version__)"], "exécution symbolique (angr-python)"),
    ("frida", ["frida", "--version"], "instrumentation dynamique"),
    ("x64dbg", ["cmd", "/c", "if", "exist", str(T / "x64dbg/release/x64/x64dbg.exe"), "echo", "present"], "débogueur (GUI) + plugin MCP"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    bad = 0
    for name, cmd, role in CHECKS:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
            text = (p.stdout + p.stderr).strip()
            first = next((line.strip() for line in text.splitlines() if line.strip()), "")
            # analyzeHeadless sans argument affiche son usage et sort en erreur : c'est la preuve qu'il démarre.
            ok = bool(first) if name in ("ghidra", "r2ghidra") else p.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            ok, first = False, type(e).__name__
        bad += not ok
        print(f"{'OK   ' if ok else 'ECHEC'} {name:13s} {first[:60]:60s} {role}")
    if "--mcp" in sys.argv:
        print()
        bad += subprocess.run([str(T / "venvs/re/Scripts/python.exe"), str(LAB / "Setup/scripts/mcp_check.py")]).returncode != 0
    print(f"\n{'Tout répond.' if not bad else f'{bad} vérification(s) en échec.'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
