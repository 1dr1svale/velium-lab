"""Tool Integration Manager: detection, version checks, safe invocation.
Never assumes a tool is installed. All subprocess calls have timeouts and
use argument lists (no shell)."""
from __future__ import annotations
import shutil, subprocess, json
from dataclasses import dataclass, asdict
from pathlib import Path

@dataclass
class ToolSpec:
    name: str
    candidates: list  # executable names or relative paths under tools_dir
    version_args: list
    role: str = ""
    min_version: str = ""

DEFAULT_TOOLS = [
    ToolSpec("ghidra", ["ghidra"], ["--version"], "decompiler (headless)"),
    ToolSpec("radare2", ["radare2","r2"], ["-v"], "disassembler / scriptable analysis"),
    ToolSpec("x64dbg", ["x64dbg"], ["--version"], "debugger (GUI)"),
    ToolSpec("frida", ["frida"], ["--version"], "dynamic instrumentation"),
    ToolSpec("angr", ["angr"], ["--version"], "symbolic execution (python -m angr)"),
    ToolSpec("unicorn", ["unicorn"], ["--version"], "CPU emulation (python module)"),
    ToolSpec("diec", ["diec","die"], ["--version"], "compiler/packer detection (Detect It Easy)"),
    ToolSpec("floss", ["floss"], ["--version"], "obfuscated string extraction"),
    ToolSpec("capa", ["capa"], ["--version"], "capability detection"),
    ToolSpec("yara-x", ["yara-x","yr"], ["--version"], "YARA-X rules"),
    ToolSpec("upx", ["upx"], ["--version"], "UPX packer/unpacker"),
    ToolSpec("python3", ["python3","python"], ["--version"], "analysis runtime"),
]

def _resolve(spec: ToolSpec, tools_dir=None, overrides=None):
    overrides = overrides or {}
    if spec.name in overrides and overrides[spec.name]:
        p = Path(overrides[spec.name])
        return str(p) if p.exists() else overrides[spec.name]
    for cand in spec.candidates:
        if "/" in cand or "\\" in cand:
            if tools_dir:
                p = Path(tools_dir)/cand
                if p.exists(): return str(p)
            continue
        found = shutil.which(cand)
        if found: return found
    return None

def parse_version(text: str):
    import re
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", text or "")
    return m.group(1) if m else ""

def detect_tool(spec: ToolSpec, tools_dir=None, overrides=None, timeout=15):
    exe = _resolve(spec, tools_dir, overrides)
    info = {"name": spec.name, "role": spec.role, "executable": exe, "found": exe is not None, "version": "", "error": ""}
    if not exe:
        info["error"] = "not found (install it or set tool_paths in config)"; return info
    # python-module tools (angr/unicorn) may not be CLIs; try import check via -c only for python3 itself skipped
    try:
        p = subprocess.run([exe]+spec.version_args, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "") + (p.stderr or "")
        info["version"] = parse_version(out) or out.strip().splitlines()[0][:120] if out.strip() else ""
        info["returncode"] = p.returncode
        if p.returncode != 0 and not info["version"]:
            info["error"] = f"exited {p.returncode}: {out.strip()[:200]}"
    except FileNotFoundError as e:
        info["error"] = str(e); info["found"]=False
    except subprocess.TimeoutExpired:
        info["error"] = f"timeout after {timeout}s"
    except Exception as e:
        info["error"] = str(e)
    return info

def detect_all(config=None, timeout=15):
    tools_dir = getattr(config, "tools_dir", None) if config else None
    overrides = getattr(config, "tool_paths", {}) if config else {}
    return [detect_tool(s, tools_dir, overrides, timeout) for s in DEFAULT_TOOLS]

def run_tool(argv, timeout=120, cwd=None):
    """Safe runner: list argv, no shell, timeout enforced. Returns dict."""
    if not argv: return {"ok": False, "error": "empty argv"}
    exe = shutil.which(argv[0]) or (argv[0] if Path(argv[0]).exists() else None)
    if not exe: return {"ok": False, "error": f"executable not found: {argv[0]}"}
    try:
        p = subprocess.run([exe]+list(argv[1:]), capture_output=True, text=True, timeout=timeout, cwd=cwd)
        return {"ok": p.returncode==0, "returncode": p.returncode, "stdout": p.stdout[:20000], "stderr": p.stderr[:5000]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout after {timeout}s"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
