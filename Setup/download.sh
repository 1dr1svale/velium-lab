#!/usr/bin/env bash
# Télécharge toutes les archives du manifest dans .dl/ (reprise possible).
LAB="$(cd "$(dirname "$0")/.." && pwd)"; mkdir -p "$LAB/.dl"; cd "$LAB/.dl"
grep -v '^#' "$LAB/Setup/manifest.txt" | grep '|' | while IFS='|' read -r name url; do echo "$name $url"; done \
 | xargs -P 5 -n 2 sh -c 'if [ -f "$0.ok" ]; then echo "skip $0"; else curl -sSL --fail --retry 4 --retry-delay 3 -o "$0" "$1" && touch "$0.ok" && echo "ok   $0" || echo "FAIL $0"; fi'
echo "DOWNLOADS DONE"
