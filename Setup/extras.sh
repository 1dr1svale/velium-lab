#!/usr/bin/env bash
# Optional tools listed in Setup/extras.txt, plus REA (npm package run by the bundled Node).
# Never fails the whole setup: what could not be installed is listed in .dl/extras.failed.
D="$(cd "$(dirname "$0")" && pwd)"; LAB="$(dirname "$D")"; T="$LAB/Tools"; DL="$LAB/.dl"
TAR=/c/Windows/System32/tar.exe
mkdir -p "$DL"; : > "$DL/extras.failed"
fail() { echo "   warn  $1"; echo "$1" >> "$DL/extras.failed"; }

fetch() { # fetch <file> <url> <sha256|->   -> 0 if .dl/<file> is present and verified
  local f="$DL/$1" url="$2" sha="$3" got
  if [ ! -f "$f.ok" ]; then
    curl -sSL --fail --retry 4 --retry-delay 3 -C - -o "$f" "$url" || { rm -f "$f"; return 1; }
    if [ "$sha" != "-" ]; then
      got="$(sha256sum "$f" | cut -d' ' -f1)"
      [ "$got" = "$sha" ] || { echo "   checksum mismatch for $1"; rm -f "$f"; return 1; }
    fi
    touch "$f.ok"
  fi
  return 0
}

unpack() { # unpack <archive> <dest>: extract, flattening a single top-level folder
  local a="$1" d="$2" tmp="$DL/_x.$$"
  rm -rf "$tmp"; mkdir -p "$tmp" "$d"
  "$TAR" -xf "$a" -C "$tmp" || { rm -rf "$tmp"; return 1; }
  local n; n="$(ls -A "$tmp" | wc -l)"
  if [ "$n" -eq 1 ] && [ -d "$tmp/$(ls -A "$tmp")" ]; then cp -r "$tmp/$(ls -A "$tmp")/." "$d/"; else cp -r "$tmp/." "$d/"; fi
  rm -rf "$tmp"
}

grep -v '^#' "$D/extras.txt" | grep '|' | while IFS='|' read -r kind dest file url sha; do
  marker="$T/$dest/.installed-$file"
  [ -f "$marker" ] && continue
  fetch "$file" "$url" "$sha" || { fail "$dest ($file): download failed"; continue; }
  mkdir -p "$T/$dest"
  case "$kind" in
    zip)  unpack "$DL/$file" "$T/$dest" ;;
    file) cp "$DL/$file" "$T/$dest/$file" ;;
    xz)   xz -dc "$DL/$file" > "$T/$dest/${file%.xz}" ;;
    *)    false ;;
  esac && { touch "$marker"; echo "   ok    $dest ($file)"; } || fail "$dest ($file): unpack failed"
done

# REA runs on the Node downloaded above; installed inside Tools/rea, nothing global.
if [ -f "$T/node/node.exe" ]; then
  if [ -f "$T/rea/node_modules/rea-agents/package.json" ]; then
    :
  else
    mkdir -p "$T/rea"
    [ -f "$T/rea/package.json" ] || printf '{\n  "name": "lab-rea",\n  "private": true\n}\n' > "$T/rea/package.json"
    ( cd "$T/rea" && PATH="$T/node:$PATH" "$T/node/npm.cmd" install rea-agents@6.9.0 --no-audit --no-fund --loglevel=error ) > "$DL/rea-install.log" 2>&1 \
      && echo "   ok    rea (rea-agents 6.9.0)" || fail "rea: npm install failed (see .dl/rea-install.log)"
  fi
else
  fail "rea: skipped, Node did not install"
fi
exit 0
