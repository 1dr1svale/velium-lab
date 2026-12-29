"""UnknownCheats MCP server: browsing, reading, search and download with the user's account."""
from __future__ import annotations

import json
import re
from urllib.parse import quote_plus

from mcp.server.fastmcp import FastMCP

import uc_parse as P
from uc_client import DOWNLOADS, UCClient, UCError

mcp = FastMCP("unknowncheats")
uc = UCClient()

MAX_OUT = 80_000
DEFAULT_FORUM = "anti-cheat-research"
DEFAULT_FORUM_ID = 185


def _cap(text: str, limit: int = MAX_OUT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n[… truncated: {len(text) - limit} more characters. Narrow the scope or paginate.]"


def _fmt_threads(data: dict, source: str) -> str:
    lines = [f"# {source} — page {data['page']}/{data['pages']} ({len(data['threads'])} threads)"]
    if data.get("error"):
        lines.append(f"Forum error: {data['error']}")
    for t in data["threads"]:
        flags = " ".join(f for f in (t.get("prefix"), "[sticky]" if t.get("sticky") else "",
                                     "[attachments]" if t.get("has_attachments") else "") if f)
        lines.append(
            f"\n- **{t['title']}** {flags}\n  id={t['thread_id']} · by {t.get('author', '?')} · "
            f"{t.get('replies', '?')} replies · {t.get('views', '?')} views · last: {t.get('last_post', '?')}\n"
            f"  {t['url']}"
        )
        if t.get("tags"):
            lines.append(f"  tags: {t['tags']}")
        if t.get("preview"):
            lines.append(f"  > {t['preview'][:300]}")
    return "\n".join(lines)


def _fmt_post(p: dict) -> str:
    head = f"## #{p.get('number') or '?'} — {p['author']} — {p['date']} (post_id={p['post_id']})"
    info = p.get("author_info") or {}
    if info:
        head += "\n" + " · ".join(f"{k}: {v}" for k, v in info.items())
    out = [head, "", p["body"]]
    if p.get("attachments"):
        out.append("\n**Attachments / files:**")
        out += [f"- {a['name']} → {a['url']}" for a in p["attachments"]]
    if p.get("images"):
        out.append("\nImages: " + ", ".join(p["images"]))
    return "\n".join(out)


async def _thread_page(tid: int, page: int) -> dict:
    html = await uc.fetch(f"{P.BASE}showthread.php?t={tid}&page={page}")
    data = P.parse_thread(html)
    if data["posts"]:
        uc.cache.save_thread_page(tid, data)
    return data


# ---------------------------------------------------------------------- tools

@mcp.tool()
async def uc_status() -> str:
    """Check the session (signed-in account or guest) and the local cache status."""
    html = await uc.fetch(P.BASE + DEFAULT_FORUM + "/")
    user = P.detect_login(html)
    return json.dumps({
        "logged_in": user is not None,
        "username": user,
        "cache": uc.cache.stats(),
        "downloads_dir": str(DOWNLOADS),
    }, ensure_ascii=False, indent=1)


@mcp.tool()
async def uc_list_threads(forum: str = DEFAULT_FORUM, page: int = 1) -> str:
    """List the threads of a forum section (title, id, author, replies, views, last post, preview).

    forum : section slug (e.g. "anti-cheat-research", "anti-cheat-bypass") OR a full UC listing URL
            (forum page, search results page).
    page  : page number (30 threads per page). Ignored if `forum` is a URL.
    """
    if forum.startswith("http"):
        url, slug = forum, "?"
    else:
        slug = forum.strip("/")
        url = f"{P.BASE}{slug}/" + (f"index{page}.html" if page > 1 else "")
    data = P.parse_thread_list(await uc.fetch(url))
    if slug != "?":
        uc.cache.save_listing(slug, data["threads"])
    return _cap(_fmt_threads(data, slug if slug != "?" else url))


@mcp.tool()
async def uc_get_thread(thread: str, page: int = 1, all_pages: bool = False, max_pages: int = 10) -> str:
    """Open a thread and return the original post and replies (text, code, quotes, links, attachments).

    thread    : numeric id or thread URL (a post URL `...-postNNN.html` works too).
    page      : thread page to read (≈ 20 posts per page). Use page=9999 for the last page.
    all_pages : read all pages starting at `page` (at most `max_pages`).
    """
    tid = P.thread_id_from(thread)
    if tid is None:
        raise UCError(f"Could not find the thread id in: {thread}")
    data = await _thread_page(tid, page)
    pages = [data]
    if all_pages:
        while pages[-1]["page"] < pages[-1]["pages"] and len(pages) < max_pages:
            pages.append(await _thread_page(tid, pages[-1]["page"] + 1))
    first, last = pages[0], pages[-1]
    out = [f"# {first['title']}", f"thread_id={tid} · {first.get('url') or ''}",
           f"pages read: {first['page']}–{last['page']} of {last['pages']}"]
    if first.get("error"):
        out.append(f"Forum error: {first['error']}")
    for d in pages:
        out += ["", *[_fmt_post(p) + "\n" for p in d["posts"]]]
    if last["page"] < last["pages"]:
        out.append(f"\n[More: page={last['page'] + 1}]")
    return _cap("\n".join(out))


@mcp.tool()
async def uc_get_post(post_id: int) -> str:
    """Return a specific post by its post_id (from the cache, otherwise by opening the page that contains it)."""
    row = uc.cache.post(post_id)
    if row is None:
        html = await uc.fetch(f"{P.BASE}showthread.php?p={post_id}")
        data = P.parse_thread(html)
        tid = P.thread_id_from(data.get("url") or "") or 0
        if tid and data["posts"]:
            uc.cache.save_thread_page(tid, data)
        for p in data["posts"]:
            if p["post_id"] == post_id:
                return f"# {data['title']} (thread_id={tid})\n\n" + _fmt_post(p)
        raise UCError(f"Post {post_id} not found on the returned page.")
    meta = json.loads(row["meta"])
    t = uc.cache.thread(row["thread_id"])
    return f"# {t['title'] if t else ''} (thread_id={row['thread_id']})\n\n" + _fmt_post({**dict(row), **meta})


@mcp.tool()
async def uc_search(query: str, forum_id: int | None = DEFAULT_FORUM_ID, title_only: bool = False,
                    show_posts: bool = False) -> str:
    """Search the site via the forum search engine (requires being signed in).

    forum_id   : 185 = Anti-Cheat Research (default); None = whole site.
    title_only : search titles only.
    show_posts : results as posts rather than threads (returned as plain text).
    Get the next page with uc_list_threads(forum=<next page url>) or uc_open.
    """
    url = (f"{P.BASE}search.php?do=process&query={quote_plus(query)}&childforums=1"
           f"&showposts={int(show_posts)}&titleonly={int(title_only)}&sortby=lastpost&order=descending")
    if forum_id:
        url += f"&forumchoice[]={forum_id}"
    html = await uc.fetch(url)
    if not show_posts:
        data = P.parse_thread_list(html)
        if data["threads"]:
            nxt = re.search(r'href="([^"]*search\.php\?searchid=\d+[^"]*page=2[^"]*)"', html)
            footer = f"\n\nNext page: {P.clean_url(nxt.group(1).replace('&amp;', '&'))}" if nxt else ""
            return _cap(_fmt_threads(data, f"search \"{query}\"") + footer)
    page = P.parse_generic(html)
    return _cap(f"# {page['title']}\n\n{page['text']}")


@mcp.tool()
async def uc_search_cache(query: str, limit: int = 20) -> str:
    """Full-text search (FTS5) over posts already fetched locally. Instant, no request to the site.

    FTS5 syntax: words, "exact phrase", OR, NOT, prefix*  (e.g. `"hwid" AND spoof*`).
    """
    rows = uc.cache.search(query, limit)
    if not rows:
        return "No results in the cache. Use uc_search (site) or uc_sync to fill the cache."
    return "\n\n".join(
        f"- **{r['title']}** — #{r['number']} {r['author']} ({r['date']})\n"
        f"  thread_id={r['thread_id']} post_id={r['post_id']} {r['url'] or ''}\n  {r['snip']}"
        for r in rows
    )


@mcp.tool()
async def uc_open(url: str, offset: int = 0, max_chars: int = 20000) -> str:
    """Open any unknowncheats.me page (profile, downloads section, file page, wiki…)
    and return its text, links and detected file links. `offset` paginates long pages."""
    page = P.parse_generic(await uc.fetch(url))
    text = page["text"][offset:offset + max_chars]
    more = len(page["text"]) - offset - len(text)
    out = [f"# {page['title']}", P.clean_url(url), "", text]
    if more > 0:
        out.append(f"\n[… {more} characters remaining: offset={offset + max_chars}]")
    if page["file_links"]:
        out.append("\n## File links\n" + "\n".join(f"- {l['name']} → {l['url']}" for l in page["file_links"]))
    out.append("\n## Links\n" + "\n".join(f"- {l['text']} → {l['url']}" for l in page["links"][:200]))
    return _cap("\n".join(out))


@mcp.tool()
async def uc_download(url: str, subdir: str | None = None) -> str:
    """Download a file from UnknownCheats (attachment.php attachment, downloads section file…)
    with the signed-in session. The file is quarantined in data/downloads/<subdir> with its SHA-256.
    If the URL is an HTML page (landing page), return the candidate download links.
    NEVER execute downloaded files."""
    res = await uc.download(url, subdir=subdir, thread_id=P.thread_id_from(url))
    return json.dumps(res, ensure_ascii=False, indent=1)


@mcp.tool()
async def uc_click_download(page_url: str, link_text: str, subdir: str | None = None) -> str:
    """For JavaScript-triggered downloads: open `page_url`, click the first element
    containing `link_text` (e.g. "Download"), then save the file to quarantine."""
    res = await uc.click_download(page_url, link_text, subdir=subdir)
    return json.dumps(res, ensure_ascii=False, indent=1)


@mcp.tool()
async def uc_sync(forum: str = DEFAULT_FORUM, start_page: int = 1, pages: int = 1,
                  max_thread_pages: int = 5, refresh: bool = False) -> str:
    """Fill the local cache: walk `pages` pages of the section and fetch every thread that is new or
    has new replies (up to `max_thread_pages` pages per thread). Honors the delay between requests,
    so it is slow (≈ 3–5 s per page): start small (pages=1)."""
    slug = forum.strip("/")
    fetched = skipped = 0
    errors = []
    for n in range(start_page, start_page + pages):
        html = await uc.fetch(f"{P.BASE}{slug}/" + (f"index{n}.html" if n > 1 else ""))
        listing = P.parse_thread_list(html)
        uc.cache.save_listing(slug, listing["threads"])
        for t in listing["threads"]:
            if not refresh and not uc.cache.needs_refresh(t["thread_id"], t.get("replies")):
                skipped += 1
                continue
            try:
                d = await _thread_page(t["thread_id"], 1)
                while d["page"] < d["pages"] and d["page"] < max_thread_pages:
                    d = await _thread_page(t["thread_id"], d["page"] + 1)
                fetched += 1
            except UCError as e:
                errors.append(f"{t['thread_id']}: {e}")
        if n >= listing["pages"]:
            break
    return json.dumps({"threads_fetched": fetched, "threads_unchanged": skipped, "errors": errors[:20],
                       "cache": uc.cache.stats()}, ensure_ascii=False, indent=1)


@mcp.tool()
async def uc_cached_thread(thread_id: int) -> str:
    """Re-read a thread from the local cache, without a network request."""
    t = uc.cache.thread(thread_id)
    rows = uc.cache.thread_posts(thread_id)
    if not rows:
        return "Thread not in cache: use uc_get_thread."
    posts = [_fmt_post({**dict(r), **json.loads(r["meta"])}) for r in rows]
    return _cap(f"# {t['title'] if t else thread_id}\n{t['url'] if t else ''}\n\n" + "\n\n".join(posts))


@mcp.tool()
async def uc_list_downloads(limit: int = 50) -> str:
    """List already downloaded files (path, size, SHA-256, source URL)."""
    rows = uc.cache.db.execute("SELECT * FROM downloads ORDER BY fetched_at DESC LIMIT ?", (limit,)).fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=1) if rows else "No downloads."


if __name__ == "__main__":
    mcp.run()
