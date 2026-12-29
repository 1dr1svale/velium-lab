"""SHA-256 / MD5 hashing (streaming, safe for large files)."""
from __future__ import annotations
import hashlib
from pathlib import Path

def hash_file(path, chunk_size=1024*1024):
    p = Path(path)
    sha = hashlib.sha256(); md5 = hashlib.md5()
    with p.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk: break
            sha.update(chunk); md5.update(chunk)
    return {"sha256": sha.hexdigest(), "md5": md5.hexdigest(), "size": p.stat().st_size}

def hash_bytes(data: bytes):
    return {"sha256": hashlib.sha256(data).hexdigest(), "md5": hashlib.md5(data).hexdigest(), "size": len(data)}
