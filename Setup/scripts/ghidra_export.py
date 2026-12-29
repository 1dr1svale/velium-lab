"""Analyse un binaire avec Ghidra (headless) et exporte un arbre greppable.

Usage : ghidra-export <fichier> [--out DIR] [--only REGEX] [--timeout S] [--no-decomp]

Produit dans <out>/ghidra/ :
  index.json          toutes les fonctions : nom, adresse, taille, appelants, appelés, fichier .c
  functions/*.c       pseudo-code C, un fichier par fonction (<adresse>_<nom>.c)
  imports.txt  exports.txt  strings.txt (adresse<TAB>chaîne)  segments.txt
  program.json        format, architecture, compilateur, image base, point d'entrée

Le projet Ghidra est conservé dans Workspace/ghidra-projects/ : une seconde exécution
réutilise l'analyse. La cible n'est jamais exécutée.
"""
from __future__ import annotations

import argparse
import warnings
import json
import os
import re
import sys
from pathlib import Path

LAB = Path(os.environ.get("LAB_HOME") or Path(__file__).resolve().parent.parent)
warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ.setdefault("GHIDRA_INSTALL_DIR", str(LAB / "Tools" / "ghidra"))
os.environ.setdefault("JAVA_HOME", str(LAB / "Tools" / "jdk"))


def log(msg: str) -> None:
    print(f"[ghidra-export] {msg}", file=sys.stderr, flush=True)


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.$@-]", "_", name)[:80]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--out", type=Path, help="dossier de sortie (défaut : Workspace/out/<nom>)")
    ap.add_argument("--only", help="ne décompiler que les fonctions dont le nom ou l'adresse correspond à cette regex")
    ap.add_argument("--timeout", type=int, default=60, help="délai de décompilation par fonction, en secondes (défaut 60)")
    ap.add_argument("--no-decomp", action="store_true", help="index, imports et chaînes seulement")
    a = ap.parse_args()

    f = a.file.resolve()
    if not f.is_file():
        print(f"fichier introuvable : {f}", file=sys.stderr)
        return 2
    out = (a.out or LAB / "Workspace" / "out" / f.name).resolve() / "ghidra"
    fdir = out / "functions"
    fdir.mkdir(parents=True, exist_ok=True)
    only = re.compile(a.only) if a.only else None

    log("démarrage de Ghidra (JVM)…")
    import pyghidra

    pyghidra.start()
    projects = LAB / "Workspace" / "ghidra-projects"
    projects.mkdir(parents=True, exist_ok=True)

    log(f"import + auto-analyse de {f.name} (peut prendre plusieurs minutes sur un gros binaire)…")
    with pyghidra.open_program(str(f), project_location=str(projects), project_name=safe(f.name), analyze=True) as flat:
        from ghidra.app.decompiler import DecompInterface
        from ghidra.util.task import ConsoleTaskMonitor

        prog = flat.getCurrentProgram()
        listing = prog.getListing()
        fm = prog.getFunctionManager()
        mon = ConsoleTaskMonitor()

        (out / "program.json").write_text(json.dumps({
            "name": str(prog.getName()),
            "format": str(prog.getExecutableFormat()),
            "language": str(prog.getLanguageID()),
            "compiler": str(prog.getCompilerSpec().getCompilerSpecID()),
            "image_base": str(prog.getImageBase()),
            "min_address": str(prog.getMinAddress()),
            "max_address": str(prog.getMaxAddress()),
            "function_count": int(fm.getFunctionCount()),
            "sha256": str(prog.getExecutableSHA256()),
        }, indent=2), encoding="utf-8")

        with (out / "segments.txt").open("w", encoding="utf-8") as fh:
            for b in prog.getMemory().getBlocks():
                perm = ("r" if b.isRead() else "-") + ("w" if b.isWrite() else "-") + ("x" if b.isExecute() else "-")
                fh.write(f"{b.getStart()}\t{b.getEnd()}\t{perm}\t{b.getName()}\n")

        st = prog.getSymbolTable()
        with (out / "imports.txt").open("w", encoding="utf-8") as fh:
            for s in st.getExternalSymbols():
                fh.write(f"{s.getParentNamespace().getName()}!{s.getName()}\n")
        with (out / "exports.txt").open("w", encoding="utf-8") as fh:
            for addr in st.getExternalEntryPointIterator():
                s = st.getPrimarySymbol(addr)
                fh.write(f"{addr}\t{s.getName() if s else ''}\n")

        n_str = 0
        with (out / "strings.txt").open("w", encoding="utf-8") as fh:
            for d in listing.getDefinedData(True):
                if d.hasStringValue():
                    v = str(d.getValue()).replace("\r", "\\r").replace("\n", "\\n")
                    fh.write(f"{d.getAddress()}\t{v}\n")
                    n_str += 1

        dec = None
        if not a.no_decomp:
            dec = DecompInterface()
            dec.openProgram(prog)

        funcs = list(fm.getFunctions(True))
        log(f"{len(funcs)} fonctions, {n_str} chaînes ; export en cours…")
        index, n_ok, n_fail = [], 0, 0
        for i, fn in enumerate(funcs, 1):
            addr, name = str(fn.getEntryPoint()), str(fn.getName())
            entry = {
                "name": name,
                "address": addr,
                "size": int(fn.getBody().getNumAddresses()),
                "signature": str(fn.getPrototypeString(False, True)),
                "thunk": bool(fn.isThunk()),
                "external": bool(fn.isExternal()),
                "callers": sorted({str(c.getName()) for c in fn.getCallingFunctions(mon)}),
                "callees": sorted({str(c.getName()) for c in fn.getCalledFunctions(mon)}),
                "file": None,
            }
            wanted = dec is not None and not fn.isExternal() and (only is None or only.search(name) or only.search(addr))
            if wanted:
                r = dec.decompileFunction(fn, a.timeout, mon)
                df = r.getDecompiledFunction() if r and r.decompileCompleted() else None
                if df is not None:
                    rel = f"functions/{addr}_{safe(name)}.c"
                    (out / rel).write_text(f"// {name} @ {addr}  ({entry['size']} octets)\n{df.getC()}", encoding="utf-8")
                    entry["file"] = rel
                    n_ok += 1
                else:
                    entry["decompile_error"] = str(r.getErrorMessage()) if r else "pas de résultat"
                    n_fail += 1
            index.append(entry)
            if i % 500 == 0:
                log(f"  {i}/{len(funcs)}")
        (out / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")

    print(f"export : {out}")
    print(f"fonctions : {len(index)}  décompilées : {n_ok}  échecs : {n_fail}  chaînes : {n_str}")
    print("chercher : grep -rn <motif> functions/   |   xrefs d'une fonction : index.json (callers / callees)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
