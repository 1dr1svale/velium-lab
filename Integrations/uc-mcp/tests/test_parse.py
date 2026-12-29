"""Parser tests on real saved pages (guest view). Run: python -m pytest tests -q"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import uc_parse as P  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return (FIX / name).read_text(encoding="cp1252", errors="replace")


def test_thread_list():
    d = P.parse_thread_list(load("forum.html"))
    assert (d["page"], d["pages"]) == (1, 324)
    assert len(d["threads"]) >= 30
    t = next(t for t in d["threads"] if t["thread_id"] == 779700)
    assert t["prefix"] == "[Information]"
    assert t["author"] == "Ketaminess"
    assert (t["replies"], t["views"]) == (6, 1185)
    assert "?s=" not in t["url"]


def test_thread_posts_code_and_links():
    d = P.parse_thread(load("thread_333662.html"))
    assert (d["page"], d["pages"]) == (1, 18)
    assert len(d["posts"]) == 20
    first = d["posts"][0]
    assert first["number"] == 1 and first["author"] == "apexlegends"
    assert "```" in first["body"]
    assert any("github.com" in l for l in first["links"])


def test_quotes():
    d = P.parse_thread(load("thread_779700.html"))
    assert len(d["posts"]) == 7
    assert any("\n> " in p["body"] for p in d["posts"])


def test_login_and_ids():
    assert P.detect_login(load("forum.html")) is None
    assert P.thread_id_from("https://www.unknowncheats.me/forum/anti-cheat-research/779700-x-post4851634.html") == 779700
    assert P.thread_id_from("https://www.unknowncheats.me/forum/showthread.php?t=42&page=2") == 42
    assert P.thread_id_from("779700") == 779700
