#!/usr/bin/env python3
"""
kdbroker - keeps a kd.exe (KDNET) session alive and exposes it to agents over local HTTP.

Why: kd is interactive (prompt, Ctrl+C to break in). An agent cannot drive a console.
The broker owns kd, logs EVERYTHING (DbgPrint included) to artifacts/kd/kd.log, detects the
prompt / bugchecks, and accepts commands in request/response form.

  kdbroker.py start  --root R            start the daemon (hidden console)
  kdbroker.py status --root R
  kdbroker.py cmd    --root R --command "!analyze -v" [--timeout 120] [--autobreak]
  kdbroker.py break  --root R            Ctrl+C -> target broken in
  kdbroker.py go     --root R            g
  kdbroker.py log    --root R [--tail 200 | --since OFFSET]
  kdbroker.py stop   --root R

Every command prints a JSON object {ok, data, error}. Stdlib only.
"""
import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PROMPT_RE = re.compile(rb"(?:^|\n)(?:\d+: )?kd> $")
BUGCHECK_RE = re.compile(rb"Fatal System Error: (0x[0-9A-Fa-f]+)")
CONNECTED_RE = re.compile(rb"Connected to target|Kernel Debugger connection established")
MAX_BUF = 50 * 1024 * 1024
GO_RE = re.compile(r"^\s*(g|gh|gn|gu|p|t)\b", re.I)


def out(ok, data=None, error=None):
    print(json.dumps({"ok": ok, "data": data, "error": error}, ensure_ascii=False))
    sys.exit(0 if ok else 1)


def load_cfg(root):
    with open(os.path.join(root, "lab.config.json"), encoding="utf-8-sig") as f:
        return json.load(f)


def kd_dir(root):
    d = os.path.join(root, "artifacts", "kd")
    os.makedirs(d, exist_ok=True)
    return d


def state_path(root):
    return os.path.join(kd_dir(root), "broker.json")


def sym_path(root, cfg):
    def res(p):
        return p if os.path.isabs(p) else os.path.join(root, p)
    parts = ["srv*%s*https://msdl.microsoft.com/download/symbols" % res(cfg.get("symbolCache", "symbols"))]
    parts += [res(p) for p in cfg.get("extraSymbolPaths", [])]
    return ";".join(parts)


# ----------------------------------------------------------------------------- daemon
class Broker:
    def __init__(self, root):
        self.root = root
        cfg = load_cfg(root)
        kdn = cfg["kdnet"]
        kd = os.path.join(cfg["debuggersDir"], "kd.exe")
        if not os.path.exists(kd):
            raise SystemExit("kd.exe not found: " + kd)
        self.log_path = os.path.join(kd_dir(root), "kd.log")
        self.log = open(self.log_path, "ab", buffering=0)
        self.log.write(("\n===== kdbroker start %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode())
        argv = [kd, "-k", "net:port=%d,key=%s" % (kdn["port"], kdn["key"]), "-y", sym_path(root, cfg)]
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, bufsize=0)
        # Ignore Ctrl+C in the broker itself (kd, already spawned, keeps receiving it).
        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, True)
        self.buf = bytearray()
        self.base = 0                      # absolute offset of buf[0]
        self.lock = threading.Lock()
        self.cmd_lock = threading.Lock()
        self.at_prompt = False
        self.connected = False
        self.last_bugcheck = None
        self.last_bugcheck_time = None
        self.started = time.time()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while True:
            try:
                chunk = self.proc.stdout.read(65536)
            except Exception:
                chunk = b""
            if not chunk:
                break
            self.log.write(chunk)
            with self.lock:
                self.buf += chunk
                if len(self.buf) > MAX_BUF:
                    drop = len(self.buf) - MAX_BUF // 2
                    del self.buf[:drop]
                    self.base += drop
                tail = bytes(self.buf[-4096:])
                self.at_prompt = bool(PROMPT_RE.search(tail[-64:]))
                if CONNECTED_RE.search(chunk):
                    self.connected = True
                m = BUGCHECK_RE.search(tail)
                if m and m.group(1).decode() != self.last_bugcheck:
                    self.last_bugcheck = m.group(1).decode()
                    self.last_bugcheck_time = time.strftime("%Y-%m-%dT%H:%M:%S")

    def size(self):
        with self.lock:
            return self.base + len(self.buf)

    def text_since(self, off):
        with self.lock:
            i = max(0, off - self.base)
            return bytes(self.buf[i:]).decode("utf-8", "replace")

    def status(self):
        return {
            "running": self.proc.poll() is None,
            "connected": self.connected,
            "atPrompt": self.at_prompt,
            "targetState": "broken-in" if self.at_prompt else ("running" if self.connected else "waiting-for-target"),
            "lastBugcheck": self.last_bugcheck,
            "lastBugcheckTime": self.last_bugcheck_time,
            "logSize": self.size(),
            "log": self.log_path,
            "uptimeSec": int(time.time() - self.started),
        }

    def _wait_prompt(self, start, timeout):
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if self.at_prompt and self.base + len(self.buf) > start:
                    return True
            if self.proc.poll() is not None:
                return False
            time.sleep(0.05)
        return False

    def brk(self, timeout=30):
        if self.at_prompt:
            return {"alreadyBroken": True, "output": ""}
        start = self.size()
        ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0)   # CTRL_C_EVENT to the console group
        ok = self._wait_prompt(start, timeout)
        return {"brokenIn": ok, "output": self.text_since(start)[-20000:]}

    def cmd(self, command, timeout=120, autobreak=False):
        with self.cmd_lock:
            pre = None
            if not self.at_prompt:
                if not autobreak:
                    raise RuntimeError("target running: call kd-break first (or --autobreak)")
                pre = self.brk(30)
                if not pre.get("brokenIn") and not pre.get("alreadyBroken"):
                    raise RuntimeError("break-in failed (target connected?)")
            start = self.size()
            with self.lock:
                self.at_prompt = False
            self.proc.stdin.write((command + "\n").encode())
            self.proc.stdin.flush()
            if GO_RE.match(command) and command.strip().lower() in ("g", "gh", "gn"):
                time.sleep(1.0)
                return {"command": command, "output": self.text_since(start), "complete": True, "targetState": "running"}
            done = self._wait_prompt(start, timeout)
            text = self.text_since(start)
            text = PROMPT_RE.sub(b"", text.encode("utf-8", "replace")).decode("utf-8", "replace").rstrip()
            if text.startswith(command):
                text = text[len(command):].lstrip("\r\n")
            return {"command": command, "output": text, "complete": done,
                    "targetState": "broken-in" if self.at_prompt else "running"}

    def stop(self):
        try:
            if self.at_prompt:
                self.proc.stdin.write(b"g\n")
                self.proc.stdin.flush()
                time.sleep(1)
        except Exception:
            pass
        try:
            self.proc.terminate()
        except Exception:
            pass


def serve(root):
    cfg = load_cfg(root)
    port = int(cfg["kdnet"].get("brokerPort", 50555))
    broker = Broker(root)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/status":
                return self._send(200, {"ok": True, "data": broker.status()})
            if u.path == "/log":
                if "since" in q:
                    off = int(q["since"][0])
                    return self._send(200, {"ok": True, "data": {"text": broker.text_since(off), "logSize": broker.size()}})
                tail = int(q.get("tail", ["200"])[0])
                lines = broker.text_since(0).splitlines()[-tail:]
                return self._send(200, {"ok": True, "data": {"text": "\n".join(lines), "logSize": broker.size()}})
            self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            u = urlparse(self.path)
            try:
                b = self._body()
                if u.path == "/cmd":
                    return self._send(200, {"ok": True, "data": broker.cmd(b["command"], float(b.get("timeout", 120)), bool(b.get("autobreak")))})
                if u.path == "/break":
                    r = broker.brk(float(b.get("timeout", 30)))
                    return self._send(200, {"ok": bool(r.get("brokenIn") or r.get("alreadyBroken")), "data": r,
                                            "error": None if (r.get("brokenIn") or r.get("alreadyBroken")) else "no prompt after Ctrl+C (target not connected?)"})
                if u.path == "/go":
                    if not broker.at_prompt:
                        return self._send(200, {"ok": True, "data": {"targetState": "running", "note": "already running"}})
                    return self._send(200, {"ok": True, "data": broker.cmd("g", 5)})
                if u.path == "/stop":
                    self._send(200, {"ok": True, "data": {"stopped": True}})
                    broker.stop()
                    threading.Thread(target=httpd.shutdown, daemon=True).start()
                    return
                self._send(404, {"ok": False, "error": "not found"})
            except Exception as e:  # noqa: BLE001
                self._send(200, {"ok": False, "error": str(e)})

    httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
    with open(state_path(root), "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "kdPid": broker.proc.pid, "port": port, "log": broker.log_path,
                   "started": time.strftime("%Y-%m-%dT%H:%M:%S")}, f)
    try:
        httpd.serve_forever()
    finally:
        broker.stop()
        try:
            os.remove(state_path(root))
        except OSError:
            pass


# ----------------------------------------------------------------------------- client
def call(root, method, path, body=None, timeout=30):
    sp = state_path(root)
    if not os.path.exists(sp):
        raise RuntimeError("broker not started (lab kd-start)")
    with open(sp, encoding="utf-8") as f:
        port = json.load(f)["port"]
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def start(root):
    try:
        r = call(root, "GET", "/status", timeout=3)
        if r.get("ok"):
            return out(True, dict(r["data"], alreadyRunning=True))
    except Exception:
        pass
    try:
        os.remove(state_path(root))
    except OSError:
        pass
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "serve", "--root", root],
                     creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    for _ in range(50):
        time.sleep(0.2)
        try:
            r = call(root, "GET", "/status", timeout=2)
            if r.get("ok"):
                d = r["data"]
                d["note"] = ("kd waiting for the target. KDNET connects on the next guest boot "
                             "(lab restart) or right away if the guest is already trying to connect.")
                return out(True, d)
        except Exception:
            pass
    out(False, error="broker not responding after 10 s (check kd.exe, port %s)" % load_cfg(root)["kdnet"].get("brokerPort"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "serve", "status", "cmd", "break", "go", "log", "stop"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--command")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--autobreak", action="store_true")
    ap.add_argument("--since", type=int)
    ap.add_argument("--tail", type=int, default=200)
    a = ap.parse_args()
    root = os.path.abspath(a.root)

    if a.action == "serve":
        return serve(root)
    if a.action == "start":
        return start(root)
    try:
        if a.action == "status":
            r = call(root, "GET", "/status")
        elif a.action == "cmd":
            if not a.command:
                return out(False, error="--command required")
            r = call(root, "POST", "/cmd", {"command": a.command, "timeout": a.timeout, "autobreak": a.autobreak}, timeout=a.timeout + 40)
        elif a.action == "break":
            r = call(root, "POST", "/break", {"timeout": a.timeout}, timeout=a.timeout + 10)
        elif a.action == "go":
            r = call(root, "POST", "/go", {}, timeout=20)
        elif a.action == "log":
            q = "/log?since=%d" % a.since if a.since is not None else "/log?tail=%d" % a.tail
            r = call(root, "GET", q, timeout=20)
        elif a.action == "stop":
            r = call(root, "POST", "/stop", {}, timeout=10)
        out(bool(r.get("ok")), r.get("data"), r.get("error"))
    except Exception as e:  # noqa: BLE001
        out(False, error=str(e))


if __name__ == "__main__":
    main()
