"""Bascule la langue de réponse du lab (AGENTS.md § « Langue des réponses »).

Usage :
    lab-lang            affiche la langue courante
    lab-lang fr         passe en français
    lab-lang en         passe en anglais
    lab-lang toggle     inverse la valeur

Le fichier AGENTS.md est réécrit en UTF-8 sans toucher aux fins de ligne ni au
reste du fichier. Le changement s'applique au prochain démarrage de session
opencode (les instructions sont lues à l'ouverture).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

AGENTS = Path(__file__).resolve().parents[2] / "AGENTS.md"
VALUES = ("fr", "en")
LABELS = {"fr": "français", "en": "English"}
PATTERN = re.compile(rb"(\*\*R\xc3\xa9glage : `)(fr|en)(`\*\*)")


def read_value(raw: bytes) -> str:
    m = PATTERN.search(raw)
    if not m:
        raise SystemExit("ECHEC : ligne « **Réglage : `fr`** » introuvable dans AGENTS.md")
    return m.group(2).decode("ascii")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raw = AGENTS.read_bytes()
    current = read_value(raw)

    if len(argv) < 2:
        print(f"Langue actuelle : {current} ({LABELS[current]})")
        print(f"Changer : lab-lang {'en' if current == 'fr' else 'fr'}")
        return 0

    want = argv[1].strip().lower()
    if want in ("toggle", "switch", "flip"):
        want = "en" if current == "fr" else "fr"
    if want not in VALUES:
        print(f"Valeur invalide : {argv[1]!r} — attendu : {' | '.join(VALUES)} | toggle")
        return 2

    if want == current:
        print(f"Déjà en {want} ({LABELS[want]}) — rien à faire.")
        return 0

    new_raw, n = PATTERN.subn(
        lambda m: m.group(1) + want.encode("ascii") + m.group(3), raw, count=1
    )
    if n != 1:
        raise SystemExit("ECHEC : réécriture impossible (motif ambigu)")

    # Écriture atomique : on remplace le fichier d'un coup.
    tmp = AGENTS.with_suffix(".md.tmp")
    tmp.write_bytes(new_raw)
    tmp.replace(AGENTS)

    print(f"Langue : {current} -> {want} ({LABELS[want]})")
    print("Effectif au prochain démarrage de session opencode.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
