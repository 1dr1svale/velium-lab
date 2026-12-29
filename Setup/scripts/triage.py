"""Triage statique d'un binaire : identité, format, protections, imports, chaînes, capacités.

Usage : lab-triage <fichier> [--out DIR] [--deep]

Écrit chaque sortie d'outil dans <out>/triage/ et un SUMMARY.md lisible d'un coup.
Rien n'est exécuté : la cible est seulement lue.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

LAB = Path(os.environ.get("LAB_HOME") or Path(__file__).resolve().parent.parent)


def run(cmd: list[str], timeout: int) -> tuple[int, str]:
    """Lance un outil ; renvoie (code, sortie). Ne lève jamais : un outil absent ou lent ne doit pas tuer le triage."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (("\n[stderr]\n" + p.stderr) if p.returncode and p.stderr else "")
    except FileNotFoundError:
        return 127, f"[outil introuvable : {cmd[0]} — l'environnement est-il chargé ? (source ./env.sh)]"
    except subprocess.TimeoutExpired:
        return 124, f"[délai dépassé après {timeout}s : {' '.join(cmd[:3])} …]"


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in Counter(data).values())


def head(text: str, n: int) -> str:
    lines = text.splitlines()
    extra = f"\n… ({len(lines) - n} lignes de plus dans le fichier)" if len(lines) > n else ""
    return "\n".join(lines[:n]) + extra


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--out", type=Path, help="dossier de sortie (défaut : Workspace/out/<nom>)")
    ap.add_argument("--deep", action="store_true", help="ajoute FLOSS (chaînes de pile / décodées) — lent")
    a = ap.parse_args()

    f = a.file.resolve()
    if not f.is_file():
        print(f"fichier introuvable : {f}", file=sys.stderr)
        return 2
    out = (a.out or LAB / "Workspace" / "out" / f.name).resolve() / "triage"
    out.mkdir(parents=True, exist_ok=True)

    data = f.read_bytes()
    ident = {
        "path": str(f),
        "size": len(data),
        "md5": hashlib.md5(data).hexdigest(),
        "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "entropy": round(entropy(data), 3),
        "magic": data[:16].hex(" "),
    }
    (out / "identity.json").write_text(json.dumps(ident, indent=2), encoding="utf-8")

    steps: list[tuple[str, str, list[str], int]] = [
        ("die", "die.txt", ["diec", "-d", "-u", str(f)], 120),
        ("die-entropy", "die_entropy.txt", ["diec", "-e", str(f)], 120),
        ("info", "r2_info.txt", ["rabin2", "-I", str(f)], 60),
        ("sections", "r2_sections.txt", ["rabin2", "-S", str(f)], 60),
        ("imports", "r2_imports.txt", ["rabin2", "-i", str(f)], 60),
        ("exports", "r2_exports.txt", ["rabin2", "-E", str(f)], 60),
        ("libs", "r2_libs.txt", ["rabin2", "-l", str(f)], 60),
        ("strings", "r2_strings.txt", ["rabin2", "-zz", str(f)], 180),
        ("capa", "capa.txt", ["capa", "-q", "--color", "never", str(f)], 900),
    ]
    if a.deep:
        steps.append(("floss", "floss.txt", ["floss", "-q", "--no", "static", "--", str(f)], 1800))

    res: dict[str, tuple[int, str]] = {}
    for key, name, cmd, timeout in steps:
        print(f"[triage] {key} …", file=sys.stderr, flush=True)
        code, text = run(cmd, timeout)
        (out / name).write_text(text, encoding="utf-8")
        res[key] = (code, text)

    def sec(title: str, key: str, n: int) -> str:
        code, text = res[key]
        note = "" if code == 0 else f" _(code {code})_"
        return f"## {title}{note}\n```\n{head(text.strip(), n)}\n```\n"

    ent = ident["entropy"]
    ent_note = "probablement compressé ou chiffré → skill `unpacking`" if ent >= 7.2 else "normal pour du code non packé"
    summary = [
        f"# Triage — {f.name}\n",
        f"- chemin : `{f}`\n- taille : {ident['size']:,} octets\n- sha256 : `{ident['sha256']}`\n"
        f"- entropie globale : **{ent}** ({ent_note})\n- magic : `{ident['magic']}`\n",
        sec("Détection (Detect It Easy)", "die", 40),
        sec("Entropie par section", "die-entropy", 30),
        sec("En-tête / protections (rabin2 -I)", "info", 40),
        sec("Sections", "sections", 30),
        sec("Bibliothèques liées", "libs", 40),
        sec("Imports", "imports", 60),
        sec("Exports", "exports", 30),
        sec("Capacités (capa)", "capa", 120),
    ]
    if a.deep:
        summary.append(sec("Chaînes de pile / décodées (FLOSS)", "floss", 80))
    n_strings = len(res["strings"][1].splitlines())
    summary.append(
        f"## Chaînes\n{n_strings} lignes dans `r2_strings.txt` — chercher dedans avec grep "
        f"(URL, chemins, messages d'erreur, noms de classes) plutôt que de tout lire.\n"
    )
    summary.append(f"\nSorties complètes : `{out}`\n")
    (out / "SUMMARY.md").write_text("\n".join(summary), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
