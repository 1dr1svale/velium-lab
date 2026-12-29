"""Open Chrome on UnknownCheats: you sign in yourself, the session is saved to data/state.json.

Login is detected automatically (page or cookies). If it is not, press Enter in this terminal once signed in
in Chrome: the session is saved anyway and a diagnostic is written to data/login_debug.html.
Usual entry point: `lab-uc login`.
"""
import asyncio
import sys
import threading

from playwright.async_api import async_playwright

import uc_parse as P
from uc_client import CHANNEL, DATA, INIT_SCRIPT, LAUNCH_ARGS, STATE_FILE

TIMEOUT_S = 900


def _user_cookie(cookies: list[dict]) -> str | None:
    """Non-zero vBulletin `<prefix>userid` cookie = signed-in account (set with "Remember Me")."""
    for c in cookies:
        if "unknowncheats" in c["domain"] and c["name"].lower().endswith("userid") and c["value"] not in ("", "0"):
            return c["value"]
    return None


async def main():
    DATA.mkdir(parents=True, exist_ok=True)
    enter = threading.Event()
    if sys.stdin is not None and sys.stdin.isatty():
        threading.Thread(target=lambda: sys.stdin.readline() and enter.set(), daemon=True).start()  # "" = EOF, not Enter
        print("(Interactive terminal detected: Enter = confirm manually)")

    async with async_playwright() as pw:
        kw = {"headless": False, "args": LAUNCH_ARGS}
        if CHANNEL:
            kw["channel"] = CHANNEL
        browser = await pw.chromium.launch(**kw)
        ctx = await browser.new_context(storage_state=str(STATE_FILE) if STATE_FILE.exists() else None)
        await ctx.add_init_script(INIT_SCRIPT)
        page = await ctx.new_page()
        await page.goto(P.BASE + "anti-cheat-research/")
        print("1. Sign in in the Chrome window (tick \"Remember Me\"), pass any verification yourself.")
        print("2. If nothing happens once signed in, press Enter here.\n")

        user = None
        for i in range(TIMEOUT_S):
            html = ""
            try:
                html = await page.content()
                user = P.detect_login(html)
            except Exception:
                pass
            uid = _user_cookie(await ctx.cookies())
            if user or uid:
                user = user or f"userid={uid}"
                break
            if enter.is_set():
                break
            if i and i % 15 == 0:
                print(f"… waiting ({i}s) — page: {page.url}")
            await asyncio.sleep(1)

        cookies = await ctx.cookies()
        await ctx.storage_state(path=str(STATE_FILE))
        if not user:
            (DATA / "login_debug.html").write_text(await page.content(), encoding="utf-8", errors="replace")
            names = sorted({c["name"] for c in cookies if "unknowncheats" in c["domain"]})
            print("Login NOT detected. Session saved anyway.")
            print(f"Current page: {page.url}")
            print(f"UC cookies: {', '.join(names) or 'none'}")
            print(f"Diagnostic: {DATA / 'login_debug.html'}")
        else:
            print(f"Signed in ({user}). Session saved to {STATE_FILE}")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
