"""Vérifie que les serveurs MCP déclarés dans opencode.json répondent.

Usage : python Setup/scripts/mcp_check.py [nom ...]     (sans argument : tous les serveurs)

Serveurs locaux (stdio) : démarrage réel + handshake MCP + list_tools.
Serveurs distants (http) : simple test de joignabilité, **informatif** (ne fait pas
échouer le diagnostic : x64dbg / x32dbg ne sont joignables que lorsque le
débogueur est lancé).

Cas particulier Ghidra : pyghidra-mcp pose un verrou sur son projet. Si un
serveur de session a déjà ouvert ce projet, un second exemplaire échoue avec
« Unable to lock project » — ce n'est pas une panne. Dans ce cas on vérifie le
serveur sur un projet jetable et on le signale OK avec une note. Un verrou
orphelin (aucun processus vivant) est retiré.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

LAB = Path(os.environ.get("LAB_HOME") or Path(__file__).resolve().parents[2])


def _errlog():
    """Fichier temporaire réel : le client MCP le passe à subprocess (fileno requis)."""
    fd, path = tempfile.mkstemp(prefix="mcp-err-", suffix=".log")
    return os.fdopen(fd, "w+", encoding="utf-8", errors="replace"), Path(path)


def _project_args(cmd: list[str]) -> tuple[Path, str] | None:
    if "--project-path" not in cmd:
        return None
    pdir = Path(cmd[cmd.index("--project-path") + 1])
    pname = cmd[cmd.index("--project-name") + 1] if "--project-name" in cmd else "my_project"
    return pdir, pname


def _with_project(cmd: list[str], pdir: Path, pname: str) -> list[str]:
    out = list(cmd)
    out[out.index("--project-path") + 1] = str(pdir)
    if "--project-name" in out:
        out[out.index("--project-name") + 1] = pname
    return out


def _lock_owner(pdir: Path, pname: str) -> int | None:
    """PID du processus vivant qui tient le projet, sinon None (win32)."""
    if os.name != "nt":
        return None
    script = (
        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'pyghidra-mcp' } | "
        "Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress"
    )
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:  # noqa: BLE001
        return None
    raw = (cp.stdout or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    for item in data if isinstance(data, list) else [data]:
        name = str(item.get("Name") or "").lower()
        cmdline = str(item.get("CommandLine") or "")
        flat = cmdline.replace("/", "\\").lower()
        # Exécutable du serveur seulement : évite de matcher un shell dont la
        # ligne de commande cite ces chaînes (cas observé lors du test).
        if name not in ("pyghidra-mcp.exe", "python.exe", "python3.exe", "java.exe", "javaw.exe"):
            continue
        if str(pdir).lower() not in flat:
            continue
        if "--project-name" in flat and pname.lower() not in flat:
            continue
        return int(item["ProcessId"])
    return None


def _last_lines(text: str, n: int = 4) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


async def check_local(name: str, cfg: dict, want: str | None = None) -> bool:
    cmd = list(cfg["command"])
    note = ""
    proj = _project_args(cmd)
    saved_lock: Path | None = None

    if proj:
        pdir, pname = proj
        lockfile = pdir / f"{pname}.lock"
        if lockfile.exists():
            pid = _lock_owner(pdir, pname)
            if pid:
                # Instance vivante : on ne prend pas le verrou de force.
                scratch = Path(tempfile.mkdtemp(prefix="mcp-probe-"))
                cmd = _with_project(cmd, scratch, "probe")
                note = f"  [projet '{pname}' déjà ouvert par PID {pid} — testé sur un projet jetable]"
            else:
                # Verrou périmé : le retirer est sans risque, aucun processus ne le tient.
                for f in (lockfile, pdir / f"{pname}.lock~"):
                    try:
                        f.unlink()
                    except OSError:
                        pass
                note = "  [verrou périmé retiré]"

    params = StdioServerParameters(
        command=cmd[0], args=cmd[1:], env={**os.environ, **cfg.get("environment", {})},
        cwd=cfg.get("cwd") or str(LAB),
    )
    err, errpath = _errlog()
    try:
        async with asyncio.timeout(240):
            async with stdio_client(params, errlog=err) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    tools = (await s.list_tools()).tools
        names = ", ".join(t.name for t in tools[:8]) + (" …" if len(tools) > 8 else "")
        print(f"OK    {name:10s} {len(tools):3d} outils : {names}{note}")
        return True
    except Exception as e:  # noqa: BLE001 — diagnostic : on veut voir toute erreur
        try:
            err.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            detail = _last_lines(errpath.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            detail = ""
        print(f"ECHEC {name:10s} {type(e).__name__}: {e}{(' — ' + detail) if detail else ''}{note}")
        return False
    finally:
        try:
            err.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            errpath.unlink()
        except OSError:
            pass


def check_remote(name: str, cfg: dict) -> None:
    """Joignabilité seulement — informatif, ne compte pas dans le code de sortie."""
    url = str(cfg.get("url") or "")
    if not url:
        return
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    host, port = parts.hostname or "127.0.0.1", parts.port or (443 if parts.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=3):
            pass
    except OSError:
        exe = "x64dbg.exe" if name == "x64dbg" else "x32dbg.exe"
        print(f"INFO  {name:10s} arrêté — joignable seulement quand {exe} tourne")
        return
    print(f"OK    {name:10s} port {port} ouvert")


def main() -> int:
    servers = json.loads((LAB / "opencode.json").read_text(encoding="utf-8"))["mcp"]["servers"]
    wanted = sys.argv[1:]
    selected = [(n, c) for n, c in servers.items() if not wanted or n in wanted]
    if not selected:
        print(f"Serveur(s) inconnu(s) : {' '.join(wanted)}")
        return 2

    ok = True
    for n, c in selected:
        if c.get("type") == "remote":
            check_remote(n, c)
        else:
            ok &= asyncio.run(check_local(n, c))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
