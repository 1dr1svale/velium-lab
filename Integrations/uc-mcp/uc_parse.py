"""HTML parsers for UnknownCheats (vBulletin 3.8)."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode

from bs4 import BeautifulSoup, NavigableString, Tag

BASE = "https://www.unknowncheats.me/forum/"

THREAD_ID_RE = re.compile(r"/forum/[^/]+/(\d+)-[^/]*?\.html")
PAGE_OF_RE = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)")
FILE_LINK_RE = re.compile(r"(attachment\.php|downloads\.php\?do=file|/dl\.php|do=downloadfile|download\.php)", re.I)


def clean_url(url: str, base: str = BASE) -> str:
    """Absolute URL, without the vBulletin `s=` session parameter."""
    url = urljoin(base, url.strip())
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "s"]
    return urlunsplit((parts.scheme or "https", parts.netloc, parts.path, urlencode(query), parts.fragment))


def is_uc_url(url: str) -> bool:
    return urlsplit(url).netloc.lower().endswith("unknowncheats.me")


def thread_id_from(value: str | int) -> int | None:
    s = str(value).strip()
    if s.isdigit():
        return int(s)
    m = THREAD_ID_RE.search(s)
    if m:
        return int(m.group(1))
    q = dict(parse_qsl(urlsplit(s).query))
    if q.get("t", "").isdigit():
        return int(q["t"])
    return None


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip() if node else ""


def page_info(soup: BeautifulSoup) -> tuple[int, int]:
    for td in soup.select("td.vbmenu_control"):
        m = PAGE_OF_RE.search(td.get_text())
        if m:
            return int(m.group(1)), int(m.group(2))
    return 1, 1


def detect_login(html: str) -> str | None:
    """Return the signed-in username ("?" if not identifiable), or None if guest."""
    markers = ("do=logout", "logouthash", "log_out(", "usercp.php", "private.php", "Welcome,")
    if not any(m in html for m in markers):
        return None
    soup = _soup(html)
    # Login form still present in the navbar: guest.
    if soup.find("input", attrs={"name": "vb_login_username"}) and "logouthash" not in html and "do=logout" not in html:
        return None
    for node in soup.find_all(string=re.compile(r"Welcome,")):
        parent = node.parent
        strong = parent.find("strong") if parent else None
        if strong is None and parent is not None:
            strong = parent.find_next("strong")
        if strong:
            return _text(strong)
    m = re.search(r'member\.php\?u=(\d+)">My Profile', html)
    return f"userid={m.group(1)}" if m else "?"


def detect_challenge(html: str, title: str = "") -> bool:
    t = (title or "").lower()
    if "just a moment" in t or "attention required" in t:
        return True
    head = html[:30000]
    return ("cf-chl-" in head or "challenge-platform" in head) and "vbulletin" not in head.lower()


def detect_vb_error(soup: BeautifulSoup) -> str | None:
    """vBulletin error messages (no permission, thread deleted, flood...)."""
    for sel in ("td.panelsurround div.panel", "div.standard_error", "div.blockrow.restore"):
        node = soup.select_one(sel)
        if node and node.get_text(strip=True):
            return _text(node)[:600]
    return None


# --------------------------------------------------------------------- forums

def parse_thread_list(html: str) -> dict:
    """Thread list (forum page or search results in threads mode)."""
    soup = _soup(html)
    cur, total = page_info(soup)
    threads = []
    for a in soup.select('a[id^="thread_title_"]'):
        tid = int(a["id"].rsplit("_", 1)[1])
        row = a.find_parent("tr")
        item = {"thread_id": tid, "title": _text(a), "url": clean_url(a["href"])}
        if row is not None:
            title_td = row.find("td", id=f"td_threadtitle_{tid}")
            if title_td is not None:
                item["preview"] = re.sub(r"\s+", " ", title_td.get("title", "")).strip()
                div = title_td.find("div")
                prefix = div.find(string=re.compile(r"^\s*\[[^\]]+\]\s*$")) if div else None
                if prefix:
                    item["prefix"] = prefix.strip()
                tag_img = title_td.select_one('img[src*="tag.png"]')
                if tag_img and tag_img.get("alt"):
                    item["tags"] = tag_img["alt"]
                author = title_td.select_one("div.smallfont span, div.smallfont a")
                if author:
                    item["author"] = _text(author)
                if "Sticky:" in title_td.get_text() or row.find("img", src=re.compile("sticky", re.I)):
                    item["sticky"] = True
            if row.find("a", onclick=re.compile(r"attachments\(")):
                item["has_attachments"] = True
            for td in row.find_all("td", title=re.compile(r"Replies:")):
                m = re.search(r"Replies:\s*([\d,]+),\s*Views:\s*([\d,]+)", td["title"])
                if m:
                    item["replies"] = int(m.group(1).replace(",", ""))
                    item["views"] = int(m.group(2).replace(",", ""))
                last = td.select_one("div.smallfont")
                if last:
                    item["last_post"] = _text(last).replace("Go to last post", "").strip()
        threads.append(item)
    return {"page": cur, "pages": total, "threads": threads, "error": None if threads else detect_vb_error(soup)}


# -------------------------------------------------------------------- threads

def _message_to_text(msg: Tag) -> str:
    """Convert a post body to readable text (code in ``` blocks, quotes as >)."""
    msg = BeautifulSoup(str(msg), "lxml").find(id=msg.get("id"))
    for pre in msg.find_all("pre"):
        pre.replace_with(NavigableString("\n```\n" + pre.get_text().strip("\n") + "\n```\n"))
    # vB3 quote: <div class="smallfont">Quote:</div><table>...<td class="alt2">...</td></table>
    for label in msg.find_all("div", string=re.compile(r"^\s*Quote:\s*$")):
        table = label.find_next_sibling("table")
        if table is not None:
            inner = table.find("td")
            quoted = (inner or table).get_text("\n", strip=True)
            table.replace_with(NavigableString("\n" + "\n".join("> " + l for l in quoted.splitlines()) + "\n"))
        label.decompose()
    for label in msg.find_all("div", string=re.compile(r"^\s*(Code|PHP Code|HTML Code):\s*$")):
        label.decompose()
    for br in msg.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for a in msg.find_all("a", href=True):
        href = clean_url(a["href"])
        label = a.get_text(strip=True)
        if label and label != href and href.startswith("http"):
            a.replace_with(NavigableString(f"[{label}]({href})"))
    text = re.sub(r"[ \t]+\n", "\n", msg.get_text())
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def file_links(scope: Tag) -> list[dict]:
    out, seen = [], set()
    for a in scope.find_all("a", href=True):
        href = clean_url(a["href"])
        if FILE_LINK_RE.search(href) and href not in seen:
            seen.add(href)
            out.append({"name": _text(a) or href.rsplit("/", 1)[-1], "url": href})
    return out


def parse_thread(html: str) -> dict:
    soup = _soup(html)
    cur, total = page_info(soup)
    title_node = soup.select_one("td.tcat strong")
    title = _text(title_node) if title_node else _text(soup.title).replace(" - UnKnoWnCheaTs", "")
    canonical = soup.find("link", rel="canonical")
    posts = []
    for table in soup.find_all("table", id=re.compile(r"^post\d+$")):
        pid = int(table["id"][4:])
        msg = table.find(id=f"post_message_{pid}")
        if msg is None:
            continue
        heads = table.select("td.thead")
        num = table.find("a", id=f"postcount{pid}")
        author = table.select_one(".bigusername")
        info = {}
        for div in table.select("div.info"):
            t = _text(div)
            for key in ("Join Date", "Posts", "Reputation"):
                m = re.search(rf"{key}:\s*(\S+(?: \d{{4}})?)", t)
                if m:
                    info.setdefault(key.lower().replace(" ", "_"), m.group(1))
        links = []
        for a in msg.find_all("a", href=True):
            href = clean_url(a["href"])
            if href.startswith("http") and href not in links:
                links.append(href)
        images = [
            clean_url(i["src"]) for i in msg.find_all("img", src=True)
            if not any(k in i["src"] for k in ("smilies", "/images/", "/ambience/"))
        ]
        posts.append({
            "post_id": pid,
            "number": int(_text(num)) if num and _text(num).isdigit() else None,
            "date": _text(heads[0]) if heads else "",
            "author": _text(author) if author else "?",
            "author_info": info,
            "body": _message_to_text(msg),
            "links": links,
            "images": images,
            "attachments": file_links(table),
        })
    return {
        "title": title,
        "url": clean_url(canonical["href"]) if canonical and canonical.get("href") else None,
        "page": cur,
        "pages": total,
        "posts": posts,
        "error": None if posts else detect_vb_error(soup),
    }


# ---------------------------------------------------------------- free pages

def parse_generic(html: str) -> dict:
    """Main text + links of any UC page."""
    soup = _soup(html)
    for t in soup(["script", "style", "noscript", "iframe"]):
        t.decompose()
    for pre in soup.find_all("pre"):
        pre.replace_with(NavigableString("\n```\n" + pre.get_text().strip("\n") + "\n```\n"))
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    title = _text(soup.title)
    body = soup.body or soup
    text = re.sub(r"[ \t]+", " ", body.get_text("\n"))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    links, seen = [], set()
    for a in body.find_all("a", href=True):
        href = clean_url(a["href"])
        label = _text(a)
        if not href.startswith("http") or href in seen or not label:
            continue
        seen.add(href)
        links.append({"text": label[:120], "url": href})
    return {"title": title, "text": text, "links": links, "file_links": file_links(body)}
