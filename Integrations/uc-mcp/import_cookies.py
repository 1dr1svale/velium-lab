"""Import your UnknownCheats session from your regular browser into data/state.json.

Accepted source (file passed as argument, default data/cookies.txt):
  - the value of the `cookie:` header copied from DevTools (Network tab): `name=value; name2=value2`
  - a JSON export (Cookie-Editor extension or equivalent)
  - a cookies.txt file in Netscape format
The source file is deleted after import (it contains session secrets).
"""
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

import uc_parse as P
from uc_client import DATA, STATE_FILE

DOMAIN = ".unknowncheats.me"


def parse_source(text: str) -> list[dict]:
    text = text.strip().lstrip("﻿")
    if text.lower().startswith("cookie:"):
        text = text[7:].strip()
    if text.startswith("[") or text.startswith("{"):
        data = json.loads(text)
        data = data.get("cookies", data) if isinstance(data, dict) else data
        return [{"name": c["name"], "value": c["value"], "domain": c.get("domain") or DOMAIN,
                 "path": c.get("path", "/")} for c in data if "unknowncheats" in (c.get("domain") or DOMAIN)]
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    if lines and len(lines[0].split("\t")) >= 7:
        out = []
        for l in lines:
            f = l.split("\t")
            if "unknowncheats" in f[0]:
                out.append({"name": f[5], "value": f[6], "domain": f[0], "path": f[2]})
        return out
    out = []
    for part in " ".join(lines).split(";"):
        if "=" in part:
            name, value = part.strip().split("=", 1)
            out.append({"name": name, "value": value, "domain": DOMAIN, "path": "/"})
    return out


async def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "cookies.txt"
    if not src.exists():
        sys.exit(f"File not found: {src}\nPaste the cookie header value into it (see README).")
    cookies = parse_source(src.read_text(encoding="utf-8", errors="replace"))
    if not cookies:
        sys.exit("No unknowncheats cookie found in the file.")
    full = [{**c, "expires": -1, "httpOnly": False, "secure": True, "sameSite": "Lax"} for c in cookies]

    async with async_playwright() as pw:
        req = await pw.request.new_context(storage_state={"cookies": full, "origins": []})
        resp = await req.get(P.BASE + "usercp.php")
        html = (await resp.body()).decode("latin-1", errors="replace")
        await req.dispose()

    user = P.detect_login(html)
    if P.detect_challenge(html):
        print("Cloudflare answered with a challenge: cannot confirm the login right now.")
    elif not user:
        sys.exit(f"Cookies imported ({', '.join(c['name'] for c in cookies)}) but the site sees you as a guest. "
                 "Check that you are signed in in your Chrome and copy the cookie header again.")
    DATA.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"cookies": full, "origins": []}, indent=1), encoding="utf-8")
    src.unlink()
    print(f"Session imported{f': signed in as {user}' if user else ''}. Saved to {STATE_FILE}")
    print(f"Source file {src.name} deleted.")


if __name__ == "__main__":
    asyncio.run(main())
