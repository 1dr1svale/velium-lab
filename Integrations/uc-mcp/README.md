# uc-mcp â€” UnknownCheats for agents

MCP server (Python, FastMCP, stdio) giving agents access to the UnknownCheats forum with
**the user's own account**: list threads, read posts and replies, search (site search and a
local SQLite FTS5 cache), open any page of the site, download attachments into a quarantine
folder. Any URL outside `unknowncheats.me` is refused.

It is registered for Claude Code, Codex and OpenCode as the `unknowncheats` server.
Agent workflow: skill `uc-research` (`.opencode/skills/uc-research/SKILL.md`).

## Setup

```
bash Setup/python.sh  # creates the venv Tools/venvs/mcp-uc (installs requirements.txt)
lab-uc login          # Chrome opens: sign in yourself, tick "Remember Me"
```

The server is declared in `opencode.json`, `.mcp.json` (Claude Code) and `.codex/config.toml`
(paths relative to the lab folder). Restart the agent afterwards. Requires Google Chrome (or set
`UC_BROWSER_CHANNEL`). Check: `lab-doctor --mcp` or `lab-uc test`.

### If sign-in fails

1. `lab-uc login-persistent` â€” persistent
   Chrome profile, waits up to 15 min (for a looping Cloudflare challenge).
2. Otherwise import the session from your everyday Chrome: sign in to UC there (Remember Me)
   â†’ F12 â†’ Network â†’ reload â†’ first `/forum/â€¦` request â†’ copy the `cookie:` request header
   value into `data/cookies.txt` â†’ run `lab-uc import-cookies`. It checks the
   session, writes `data/state.json` and deletes `cookies.txt`.

## Tools

| Tool | Purpose | Network |
|---|---|---|
| `uc_status` | Signed in? + cache stats | yes |
| `uc_list_threads(forum, page)` | Threads of a section (slug or list URL) | yes |
| `uc_get_thread(thread, page, all_pages, max_pages)` | Opening post + replies | yes |
| `uc_get_post(post_id)` | One post (cache first) | if not cached |
| `uc_search(query, forum_id, title_only, show_posts)` | Forum search (185 = Anti-Cheat Research) | yes |
| `uc_search_cache(query, limit)` | Local FTS5 search | no |
| `uc_cached_thread(thread_id)` | Thread from the cache | no |
| `uc_open(url, offset, max_chars)` | Any unknowncheats.me page | yes |
| `uc_download(url, subdir)` | File â†’ `data/downloads/` + SHA-256 + Zone.Identifier | yes |
| `uc_click_download(page_url, link_text, subdir)` | JavaScript-triggered download | yes |
| `uc_sync(forum, start_page, pages, max_thread_pages, refresh)` | Fill the cache | yes (slow) |
| `uc_list_downloads(limit)` | Files already fetched | no |

## Settings (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `UC_DATA_DIR` | `./data` (set in the agent configs) | Session, cache, downloads |
| `UC_MIN_DELAY` | `3` | Minimum seconds between requests (+ jitter) |
| `UC_MAX_DOWNLOAD_MB` | `300` | Max file size |
| `UC_HEADLESS` | `0` | `1` = hidden window (Cloudflare eventually blocks it) |
| `UC_BROWSER_CHANNEL` | `chrome` | `msedge`, or empty for Playwright's Chromium |
| `UC_CHALLENGE_WAIT_S` | `20` | Max wait for a Cloudflare challenge to clear |
| `UC_CDP_URL` | â€” | Attach to a running Chrome (`--remote-debugging-port`) instead of launching one |

## Security

- `data/state.json` holds session cookies: never share or commit it (`data/` is git-ignored).
- Downloaded files are untrusted: never run them on the host. Static analysis is fine;
  execution goes to the KLab VM.
- Cloudflare error from a tool: sign in again (`lab-uc login`). Do not try to bypass it.
- Respect the forum's rules: the rate limit is deliberate.

## Tests

```
lab-uc test
```

Parsers are tested on saved real pages (`tests/fixtures/`).

## Known limitations

- Attachment extraction (`attachment.php` / `downloads.php`) has not been verified on a
  live signed-in page yet.
- Cloudflare can start blocking after many requests; the only remedy is signing in again.

