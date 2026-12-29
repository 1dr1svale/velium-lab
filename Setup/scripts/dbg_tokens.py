"""Affiche des lignes `set` (cmd) ou `export` (sh) avec les jetons MCP de x64dbg / x32dbg.

Les jetons sont relus dans Tools/x64dbg/release/{x64,x32}/mcp_config.json. Si un jeton est
absent ou vide (première utilisation sur cette machine), un jeton aléatoire propre à la
machine est généré et écrit dans la config du plugin.
Usage : python dbg_tokens.py [cmd|sh]
"""
import json
import secrets
import sys
from pathlib import Path

REL = Path(__file__).resolve().parent.parent / "Tools" / "x64dbg" / "release"
PORTS = {"x64": 9094, "x32": 9095}
mode = sys.argv[1] if len(sys.argv) > 1 else "cmd"
for arch, var in (("x64", "X64DBG_MCP_TOKEN"), ("x32", "X32DBG_MCP_TOKEN")):
    f = REL / arch / "mcp_config.json"
    if not f.parent.is_dir():
        continue
    try:
        cfg = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {"IpAddress": "127.0.0.1", "Port": PORTS[arch], "AutoStart": True}
    tok = cfg.get("AuthToken")
    if not tok:
        tok = cfg["AuthToken"] = secrets.token_hex(16)
        try:
            f.write_text(json.dumps(cfg, separators=(",", ":")), encoding="utf-8")
        except OSError:
            continue
    print(f'set "{var}={tok}"' if mode == "cmd" else f"export {var}='{tok}'")
