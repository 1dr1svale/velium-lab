"""Variant of login.py with a PERSISTENT Chrome profile (data/chrome-profile).

Use when the Cloudflare challenge loops with login.py (`lab-uc login`):
  - "warm" profile: Cloudflare cookies persist from one attempt to the next;
  - cookies from data/state.json are injected into the profile at startup;
  - waits up to 15 min for the challenge to clear, then for the manual login;
  - rewrites data/state.json once the challenge is passed.

If it still loops: import_cookies.py (see README).
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

import uc_parse as P
from uc_client import CHANNEL, DATA, INIT_SCRIPT, LAUNCH_ARGS, STATE_FILE

TIMEOUT_S = 900
CHECK_URL = P.BASE + "anti-cheat-research/"
PROFILE_DIR = DATA / "chrome-profile"


async def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as pw:
        kw = {
            "user_data_dir": str(PROFILE_DIR),
            "headless": False,
            "args": LAUNCH_ARGS,
            "ignore_default_args": ["--enable-automation"],
        }
        if CHANNEL:
            kw["channel"] = CHANNEL
        ctx = await pw.chromium.launch_persistent_context(**kw)
        await ctx.add_init_script(INIT_SCRIPT)

        # Inject the vBulletin session cookies (state.json) into the profile.
        if STATE_FILE.exists():
            try:
                saved = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                cookies = [
                    {k: c[k] for k in ("name", "value", "domain", "path") if k in c}
                    for c in saved.get("cookies", [])
                    if "unknowncheats" in (c.get("domain") or "")
                ]
                if cookies:
                    await ctx.add_cookies(cookies)
                    print(f"cookies injected: {', '.join(c['name'] for c in cookies)}")
            except Exception as e:
                print(f"(state.json unreadable: {e} — persistent profile only)")

        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        print(f"Loading {CHECK_URL}")
        try:
            await page.goto(CHECK_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print(f"initial goto: {e}")

        deadline = time.monotonic() + TIMEOUT_S
        challenged = False
        user = None
        html = ""
        i = 0
        while time.monotonic() < deadline:
            try:
                html = await page.content()
                title = await page.title()
            except Exception:
                await asyncio.sleep(2)
                continue
            challenged = P.detect_challenge(html, title)
            user = P.detect_login(html)
            if not challenged:
                break
            i += 1
            if i % 5 == 1:
                print(f"  Cloudflare challenge in progress... click the checkbox in the window "
                      f"if needed ({int(time.monotonic() % 100000)}s) url={page.url}", flush=True)
            await asyncio.sleep(3)

        if challenged:
            (DATA / "fix_challenge_debug.html").write_text(html, encoding="utf-8", errors="replace")
            print("FAILED: challenge still present after the timeout.")
            print(f"Diagnostic: {DATA / 'fix_challenge_debug.html'}")
            await ctx.close()
            return 1

        # Challenge passed. If not signed in, WAIT for the manual login (window open).
        if not user:
            print("Challenge passed. Sign in now in the Chrome window "
                  "(Log in -> Remember Me). Up to 15 min...", flush=True)
            deadline_login = time.monotonic() + 900
            while time.monotonic() < deadline_login:
                try:
                    html = await page.content()
                    user = P.detect_login(html)
                    if not user:
                        # challenge reappeared during login navigation?
                        if P.detect_challenge(html, await page.title()):
                            print("  Cloudflare challenge present again, waiting...", flush=True)
                    else:
                        break
                except Exception:
                    pass
                await asyncio.sleep(3)
            if not user:
                await ctx.storage_state(path=str(STATE_FILE))
                print("FAILED: no login detected within 15 min. state.json saved anyway (cf_clearance).")
                await ctx.close()
                return 2

        # Save the cookies (fresh cf_clearance + live vBulletin session).
        await ctx.storage_state(path=str(STATE_FILE))
        print(f"OK: challenge passed, signed in ({user}). Session saved to {STATE_FILE}")

        # Check on a second page: cf_clearance must suffice without a challenge.
        await page.goto(P.BASE, wait_until="domcontentloaded", timeout=60000)
        html = await page.content()
        if P.detect_challenge(html, await page.title()):
            print("WARNING: challenge on the 2nd page — cf_clearance not kept.")
            await ctx.storage_state(path=str(STATE_FILE))
            await ctx.close()
            return 3
        await ctx.storage_state(path=str(STATE_FILE))
        print("OK: 2nd page without challenge. Fix complete.")
        await ctx.close()
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
