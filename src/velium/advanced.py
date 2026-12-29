"""Advanced analysis: comparison, xrefs (string-based), symbols, CFG-lite.
All evidence-based; no fabricated reconstruction."""
from __future__ import annotations
import difflib, hashlib
from .binary_intel import extract_strings

def compare_binaries(a: dict, b: dict):
    """Compare two analyze_file() results. Returns structured diff."""
    ha=(a.get("hashes") or {}).get("sha256",""); hb=(b.get("hashes") or {}).get("sha256","")
    sa={s["value"] for s in a.get("strings",[])}; sb={s["value"] for s in b.get("strings",[])}
    seca={s.get("name") for s in a.get("sections",[])}; secb={s.get("name") for s in b.get("sections",[])}
    return {
        "same_sha256": ha==hb and bool(ha),
        "format_a": a.get("format"), "format_b": b.get("format"),
        "arch_a": a.get("architecture"), "arch_b": b.get("architecture"),
        "sections_only_a": sorted(x for x in seca-secb if x), "sections_only_b": sorted(x for x in secb-seca if x),
        "strings_only_a": sorted(sa-sb)[:100], "strings_only_b": sorted(sb-sa)[:100],
        "imports_only_a": sorted(set(a.get("imports",[]))-set(b.get("imports",[])))[:100],
        "imports_only_b": sorted(set(b.get("imports",[]))-set(a.get("imports",[])))[:100],
    }

def string_xrefs(data: bytes, needle: str):
    """Find offsets of a string — evidence for xref-style triage (not a real CFG)."""
    if not needle: return []
    b = needle.encode("utf-8", "ignore"); offs=[]; start=0
    while True:
        i = data.find(b, start)
        if i==-1: break
        offs.append(i); start=i+1
        if len(offs)>=50: break
    return offs

def symbol_table(parsed: dict):
    return {"imports": parsed.get("imports",[]), "exports": parsed.get("exports",[]), "count": len(parsed.get("imports",[]))+len(parsed.get("exports",[]))}

def cfg_lite(parsed: dict, data: bytes):
    """Lightweight control-flow hint: entry point + section layout.
    Full CFG requires a disassembler (radare2/Ghidra) — reported honestly."""
    return {
        "entry_point": parsed.get("entry_point") or parsed.get("entry_point_rva"),
        "sections": [s.get("name") for s in parsed.get("sections",[])],
        "note": "Full CFG requires radare2/Ghidra disassembly; run via Tool Integration Manager when installed.",
        "basic_blocks_estimated": None,
    }

def disassembly_hints(data: bytes):
    return {"note": "Raw byte disassembly is not attempted without a disassembler.", "size": len(data)}
