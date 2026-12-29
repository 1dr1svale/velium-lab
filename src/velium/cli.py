"""Velium CLI: velium analyze|hash|strings|tools|compare|report|init|history"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from . import __version__
from .config import load_config
from .engine import analyze
from .hashing import hash_file
from .binary_intel import extract_strings, extract_utf16_strings
from .tools import detect_all
from .workspace import Workspace
from .reporting import write_report, to_markdown, to_json, to_html
from .advanced import compare_binaries
from .ai import run_role, ROLES

def main(argv=None):
    ap=argparse.ArgumentParser(prog="velium", description="Velium Reverse Engineering Lab")
    ap.add_argument("--version", action="version", version=f"velium {__version__}")
    ap.add_argument("--config", default=None)
    sub=ap.add_subparsers(dest="cmd", required=True)
    p=sub.add_parser("analyze"); p.add_argument("file"); p.add_argument("--json", action="store_true"); p.add_argument("--timeout", type=int, default=120)
    p=sub.add_parser("hash"); p.add_argument("file")
    p=sub.add_parser("strings"); p.add_argument("file"); p.add_argument("--min-len", type=int, default=4)
    sub.add_parser("tools")
    p=sub.add_parser("compare"); p.add_argument("a"); p.add_argument("b")
    p=sub.add_parser("report"); p.add_argument("file"); p.add_argument("--out", default="Reports"); p.add_argument("--format", default="md,json,html"); p.add_argument("--ai", action="store_true")
    p=sub.add_parser("init"); p.add_argument("--workspace", default="Workspace")
    p=sub.add_parser("project"); p.add_argument("name"); p.add_argument("--workspace", default="Workspace")
    p=sub.add_parser("history"); p.add_argument("--workspace", default="Workspace")
    p=sub.add_parser("ai"); p.add_argument("file"); p.add_argument("--role", default="architect", choices=sorted(ROLES))
    args=ap.parse_args(argv)
    cfg=load_config(args.config)
    ws=None
    if args.cmd=="analyze":
        r=analyze(args.file, timeout=args.timeout)
        print(json.dumps(r,indent=2) if args.json else to_markdown(r))
    elif args.cmd=="hash":
        print(json.dumps(hash_file(args.file),indent=2))
    elif args.cmd=="strings":
        data=Path(args.file).read_bytes()
        print(json.dumps({"ascii":extract_strings(data,args.min_len),"utf16":extract_utf16_strings(data,args.min_len)},indent=2))
    elif args.cmd=="tools":
        print(json.dumps(detect_all(cfg),indent=2))
    elif args.cmd=="compare":
        print(json.dumps(compare_binaries(analyze(args.a), analyze(args.b)),indent=2))
    elif args.cmd=="report":
        r=analyze(args.file); ai=None
        if args.ai: ai={role: run_role(role, r, cfg)["summary"] for role in ROLES}
        fmts=[f.strip() for f in args.format.split(",") if f.strip()]
        w=write_report(r, args.out, fmts, tools=detect_all(cfg), ai_summaries=ai)
        print(json.dumps(w,indent=2))
        try:
            ws=Workspace(getattr(args,"workspace","Workspace") if hasattr(args,"workspace") else cfg.workspace_dir)
            ws.record_history({"action":"report","file":str(args.file),"sha256":r.get("hashes",{}).get("sha256")})
        except Exception: pass
    elif args.cmd=="init":
        w=Workspace(args.workspace); print(f"Workspace initialized at {w.root}")
    elif args.cmd=="project":
        w=Workspace(args.workspace); d=w.create_project(args.name); print(f"Project created: {d}")
    elif args.cmd=="history":
        w=Workspace(args.workspace); print(json.dumps(w.history(),indent=2))
    elif args.cmd=="ai":
        r=analyze(args.file); print(json.dumps(run_role(args.role, r, cfg),indent=2))
    return 0

if __name__=="__main__": sys.exit(main())
