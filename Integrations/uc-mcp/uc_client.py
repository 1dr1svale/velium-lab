"""Authenticated browser (Playwright + Chrome), rate limiting, SQLite cache, downloads."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.async_api import async_playwright

import uc_parse as P

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("UC_DATA_DIR", ROOT / "data")).resolve()
STATE_FILE = DATA / "state.json"          # session cookies (sensitive)
DB_FILE = DATA / "cache.sqlite"
DOWNLOADS = DATA / "downloads"            # quarantine: never execute
MIN_DELAY = float(os.environ.get("UC_MIN_DELAY", "3"))
MAX_DOWNLOAD_MB = float(os.environ.get("UC_MAX_DOWNLOAD_MB", "300"))
# Cloudflare permanently blocks headless mode: visible mode (real window)
# clears the challenge on its own in a few seconds. UC_HEADLESS=1 forces headless.
HEADLESS_DEFAULT = "0"
HEADLESS = os.environ.get("UC_HEADLESS", HEADLESS_DEFAULT) != "0"
CHANNEL = os.environ.get("UC_BROWSER_CHANNEL", "chrome")  # "chrome", "msedge" or "" (Playwright Chromium)
CHALLENGE_WAIT_S = float(os.environ.get("UC_CHALLENGE_WAIT_S", "20"))

# Avoids the "automated" flag (anti-bot false positive; does not solve captchas)
LAUNCH_ARGS = ["--disable-blink-features=AutomationControlled"]
INIT_SCRIPT = "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"


class UCError(RuntimeError):
    pass


class ChallengeError(UCError):
    pass


def log(*a):
    print("[uc]", *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------- cache

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads(
  thread_id INTEGER PRIMARY KEY, forum TEXT, title TEXT, author TEXT, url TEXT,
  replies INTEGER, views INTEGER, pages INTEGER, last_post TEXT, preview TEXT,
  listed_at REAL, fetched_at REAL, fetched_replies INTEGER);
CREATE TABLE IF NOT EXISTS posts(
  post_id INTEGER PRIMARY KEY, thread_id INTEGER, page INTEGER, number INTEGER,
  author TEXT, date TEXT, body TEXT, meta TEXT, fetched_at REAL);
CREATE INDEX IF NOT EXISTS posts_thread ON posts(thread_id, number);
CREATE VIRTUAL TABLE IF NOT EXISTS posts_fts USING fts5(
  title, author, body, post_id UNINDEXED, thread_id UNINDEXED, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS downloads(
  sha256 TEXT, path TEXT PRIMARY KEY, url TEXT, size INTEGER, content_type TEXT,
  thread_id INTEGER, fetched_at REAL);
"""


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def save_listing(self, forum: str, threads: list[dict]):
        now = time.time()
        for t in threads:
            self.db.execute(
                """INSERT INTO threads(thread_id, forum, title, author, url, replies, views, last_post, preview, listed_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(thread_id) DO UPDATE SET forum=excluded.forum, title=excluded.title,
                     author=excluded.author, url=excluded.url, replies=excluded.replies, views=excluded.views,
                     last_post=excluded.last_post, preview=excluded.preview, listed_at=excluded.listed_at""",
                (t["thread_id"], forum, t["title"], t.get("author"), t["url"], t.get("replies"),
                 t.get("views"), t.get("last_post"), t.get("preview"), now),
            )
        self.db.commit()

    def save_thread_page(self, thread_id: int, data: dict):
        now = time.time()
        self.db.execute(
            """INSERT INTO threads(thread_id, title, url, pages, fetched_at) VALUES(?,?,?,?,?)
               ON CONFLICT(thread_id) DO UPDATE SET title=excluded.title,
                 url=COALESCE(excluded.url, threads.url), pages=excluded.pages, fetched_at=excluded.fetched_at""",
            (thread_id, data["title"], data.get("url"), data["pages"], now),
        )
        for p in data["posts"]:
            meta = json.dumps({k: p[k] for k in ("author_info", "links", "images", "attachments")})
            self.db.execute(
                "INSERT OR REPLACE INTO posts VALUES(?,?,?,?,?,?,?,?,?)",
                (p["post_id"], thread_id, data["page"], p["number"], p["author"], p["date"], p["body"], meta, now),
            )
            self.db.execute("DELETE FROM posts_fts WHERE post_id=?", (p["post_id"],))
            self.db.execute(
                "INSERT INTO posts_fts(title, author, body, post_id, thread_id) VALUES(?,?,?,?,?)",
                (data["title"], p["author"], p["body"], p["post_id"], thread_id),
            )
        if data["page"] >= data["pages"]:
            n = self.db.execute("SELECT COUNT(*) FROM posts WHERE thread_id=?", (thread_id,)).fetchone()[0]
            self.db.execute("UPDATE threads SET fetched_replies=? WHERE thread_id=?", (max(n - 1, 0), thread_id))
        self.db.commit()

    def needs_refresh(self, thread_id: int, replies: int | None) -> bool:
        row = self.db.execute("SELECT fetched_replies FROM threads WHERE thread_id=?", (thread_id,)).fetchone()
        return row is None or row["fetched_replies"] is None or (replies is not None and replies > row["fetched_replies"])

    def search(self, query: str, limit: int = 20) -> list[sqlite3.Row]:
        sql = """SELECT f.post_id, f.thread_id, f.title, f.author, p.date, p.number, t.url,
                        snippet(posts_fts, 2, '«', '»', ' … ', 40) AS snip
                 FROM posts_fts f LEFT JOIN posts p ON p.post_id=f.post_id
                 LEFT JOIN threads t ON t.thread_id=f.thread_id
                 WHERE posts_fts MATCH ? ORDER BY rank LIMIT ?"""
        try:
            return self.db.execute(sql, (query, limit)).fetchall()
        except sqlite3.OperationalError:
            quoted = " ".join('"' + w.replace('"', "") + '"' for w in query.split())
            return self.db.execute(sql, (quoted, limit)).fetchall()

    def thread_posts(self, thread_id: int) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM posts WHERE thread_id=? ORDER BY COALESCE(number, post_id)", (thread_id,)
        ).fetchall()

    def thread(self, thread_id: int):
        return self.db.execute("SELECT * FROM threads WHERE thread_id=?", (thread_id,)).fetchone()

    def post(self, post_id: int):
        return self.db.execute("SELECT * FROM posts WHERE post_id=?", (post_id,)).fetchone()

    def record_download(self, sha: str, path: Path, url: str, size: int, ctype: str, thread_id: int | None):
        self.db.execute(
            "INSERT OR REPLACE INTO downloads VALUES(?,?,?,?,?,?,?)",
            (sha, str(path), url, size, ctype, thread_id, time.time()),
        )
        self.db.commit()

    def stats(self) -> dict:
        q = lambda s: self.db.execute(s).fetchone()[0]
        return {
            "threads_listed": q("SELECT COUNT(*) FROM threads"),
            "threads_fetched": q("SELECT COUNT(*) FROM threads WHERE fetched_at IS NOT NULL"),
            "posts": q("SELECT COUNT(*) FROM posts"),
            "downloads": q("SELECT COUNT(*) FROM downloads"),
        }


# -------------------------------------------------------------------- browser

def _safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", unquote(name)).strip(" .")
    return name[:150] or "file.bin"


def _mark_of_the_web(path: Path, url: str):
    """Zone.Identifier (ZoneId=3): Windows/SmartScreen treats the file as coming from the Internet."""
    if os.name != "nt":
        return
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="ascii", errors="ignore") as f:
            f.write(f"[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl={P.BASE}\r\nHostUrl={url}\r\n")
    except OSError:
        pass


class UCClient:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        self.cache = Cache(DB_FILE)
        self._pw = self._browser = self._ctx = self._page = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._last_state_save = 0.0
        self._last_state_load = 0.0
        self.username: str | None = None

    async def _close(self):
        """Close the browser to force a session reload on the next _ensure()."""
        for attr in ("_page", "_ctx", "_browser"):
            obj = getattr(self, attr, None)
            if obj is not None:
                try:
                    await obj.close()
                except Exception:
                    pass
                setattr(self, attr, None)
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None

    async def _ensure(self):
        # Reload the session if state.json changed (e.g. re-login via `lab-uc login`).
        if STATE_FILE.exists():
            mtime = STATE_FILE.stat().st_mtime
            if self._page is not None and mtime > self._last_state_load:
                log("state.json changed, reloading the session…")
                await self._close()
        if self._page is not None:
            return

        # CDP mode: attach to the user's REAL Chrome. Turnstile
        # loops on a Playwright browser (automation detection); a
        # Chrome launched normally by the user passes the challenge.
        cdp = os.environ.get("UC_CDP_URL", "")
        if cdp:
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.connect_over_cdp(cdp)
            ctxs = self._browser.contexts
            self._ctx = ctxs[0] if ctxs else await self._browser.new_context()
            self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
            self._last_state_load = time.time()
            log("attached to the user's Chrome via CDP", cdp)
            return

        if not STATE_FILE.exists():
            raise UCError("No session: run `lab-uc login` first and sign in to UnknownCheats.")
        self._pw = await async_playwright().start()
        kw = {"headless": HEADLESS, "args": LAUNCH_ARGS}
        if CHANNEL:
            kw["channel"] = CHANNEL
        self._browser = await self._pw.chromium.launch(**kw)
        # No user-agent override: Cloudflare's cf_clearance is bound to the browser
        # fingerprint, a UA different from login.py's would invalidate it.
        self._ctx = await self._browser.new_context(
            storage_state=str(STATE_FILE), accept_downloads=True, locale="en-US"
        )
        await self._ctx.add_init_script(INIT_SCRIPT)

        async def _block(route):
            if route.request.resource_type in ("image", "media", "font", "stylesheet"):
                await route.abort()
            else:
                await route.continue_()

        await self._ctx.route("**/*", _block)
        self._page = await self._ctx.new_page()
        self._last_state_load = STATE_FILE.stat().st_mtime
        log("browser ready", self._browser.version)

    async def _throttle(self):
        wait = self._last + MIN_DELAY + random.uniform(0, MIN_DELAY / 2) - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()

    async def _save_state(self, force: bool = False):
        if self._ctx and (force or time.monotonic() - self._last_state_save > 300):
            await self._ctx.storage_state(path=str(STATE_FILE))
            self._last_state_save = time.monotonic()

    async def _wait_challenge(self, url: str) -> bool:
        """If the current page is a Cloudflare challenge, wait for it to clear automatically.

        A real browser passes this challenge on its own in a few seconds; give it time
        instead of failing immediately. Return True if the challenge was cleared.
        """
        html = await self._page.content()
        if not P.detect_challenge(html, await self._page.title()):
            return False
        log("Cloudflare challenge detected, waiting for it to clear…")
        deadline = time.monotonic() + CHALLENGE_WAIT_S
        while time.monotonic() < deadline:
            await asyncio.sleep(1)
            try:
                html = await self._page.content()
            except Exception:
                continue  # navigation in progress
            if not P.detect_challenge(html, await self._page.title()):
                return True
        # Last resort: reload the requested URL (cf_clearance may already be set)
        await self._page.goto(url, wait_until="domcontentloaded", timeout=60000)
        html = await self._page.content()
        return not P.detect_challenge(html, await self._page.title())

    async def fetch(self, url: str) -> str:
        """Load a UC page in the signed-in browser and return the HTML."""
        url = P.clean_url(url)
        if not P.is_uc_url(url):
            raise UCError(f"URL outside unknowncheats.me rejected: {url}")
        async with self._lock:
            await self._ensure()
            await self._throttle()
            resp = await self._page.goto(url, wait_until="domcontentloaded", timeout=60000)
            if await self._wait_challenge(url):
                resp = await self._page.goto(url, wait_until="domcontentloaded", timeout=60000)
                log("Cloudflare challenge cleared")
            html = await self._page.content()
            title = await self._page.title()
            if P.detect_challenge(html, title):
                raise ChallengeError(
                    "Anti-bot verification page (Cloudflare) still blocking after "
                    f"{CHALLENGE_WAIT_S:.0f} s. Run `lab-uc login` again (visible window) "
                    "and pass the verification by hand, then retry."
                )
            user = P.detect_login(html)
            if user is None and self.username:
                log("session lost")
            self.username = user
            await self._save_state()
            if resp is not None and resp.status >= 400:
                err = P.detect_vb_error(P._soup(html))
                raise UCError(f"HTTP {resp.status} on {url}" + (f" : {err}" if err else ""))
            return html

    async def download(self, url: str, subdir: str | None = None, thread_id: int | None = None) -> dict:
        """Download a file with the session cookies. If the URL returns HTML, return the candidate links."""
        url = P.clean_url(url)
        if not P.is_uc_url(url):
            raise UCError(f"URL outside unknowncheats.me rejected: {url}")
        async with self._lock:
            await self._ensure()
            await self._throttle()
            resp = await self._ctx.request.get(url, headers={"Referer": P.BASE}, timeout=120000)
            ctype = resp.headers.get("content-type", "")
            if resp.status >= 400:
                raise UCError(f"HTTP {resp.status} for {url}")
            if "text/html" in ctype:
                html = (await resp.body()).decode("latin-1", errors="replace")
                page = P.parse_generic(html)
                return {
                    "saved": False,
                    "reason": "The response is an HTML page, not a file.",
                    "page_title": page["title"],
                    "page_excerpt": page["text"][:1500],
                    "candidate_links": page["file_links"]
                    or [l for l in page["links"] if re.search(r"download|attach|dl\.php", l["url"] + l["text"], re.I)][:30],
                }
            body = await resp.body()
            if len(body) > MAX_DOWNLOAD_MB * 1024 * 1024:
                raise UCError(f"File too large ({len(body) / 1e6:.1f} MB > UC_MAX_DOWNLOAD_MB)")
            cd = resp.headers.get("content-disposition", "")
            m = re.search(r"filename\*=(?:UTF-8'')?([^;]+)", cd) or re.search(r'filename="?([^";]+)"?', cd)
            name = m.group(1) if m else urlsplit(url).path.rsplit("/", 1)[-1]
            return self._store(body, _safe_name(name), url, ctype, subdir, thread_id)

    async def click_download(self, page_url: str, link_text: str, subdir: str | None = None) -> dict:
        """Open a page and click a link/button that triggers a download (JS case)."""
        page_url = P.clean_url(page_url)
        if not P.is_uc_url(page_url):
            raise UCError(f"URL outside unknowncheats.me rejected: {page_url}")
        async with self._lock:
            await self._ensure()
            await self._throttle()
            await self._page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
            async with self._page.expect_download(timeout=120000) as info:
                await self._page.get_by_text(link_text, exact=False).first.click()
            dl = await info.value
            tmp = DATA / f".dl_{int(time.time())}"
            await dl.save_as(str(tmp))
            body = tmp.read_bytes()
            tmp.unlink()
            return self._store(body, _safe_name(dl.suggested_filename), dl.url, "", subdir, P.thread_id_from(page_url))

    def _store(self, body: bytes, name: str, url: str, ctype: str, subdir: str | None, thread_id: int | None) -> dict:
        sha = hashlib.sha256(body).hexdigest()
        folder = DOWNLOADS / _safe_name(subdir or (str(thread_id) if thread_id else "misc"))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            path = folder / f"{sha[:8]}_{name}"
        path.write_bytes(body)
        _mark_of_the_web(path, url)
        self.cache.record_download(sha, path, url, len(body), ctype, thread_id)
        return {"saved": True, "path": str(path), "size": len(body), "sha256": sha, "content_type": ctype,
                "warning": "Untrusted file: do not execute outside an analysis VM."}

    async def close(self):
        try:
            await self._save_state(force=True)
        finally:
            if self._browser:
                await self._browser.close()
            if self._pw:
                await self._pw.stop()
