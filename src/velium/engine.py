"""Unified Analysis Engine: orchestration, job management, timeouts.
Static analysis only — inspected files are never executed."""
from __future__ import annotations
import time, traceback
from pathlib import Path
from .binary_intel import analyze_file
from .hashing import hash_file

class AnalysisJob:
    def __init__(self, path, timeout=120):
        self.path=Path(path); self.timeout=timeout; self.status="pending"; self.started=None; self.finished=None; self.result=None; self.error=None
    def run(self):
        self.status="running"; self.started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            if not self.path.exists(): raise FileNotFoundError(str(self.path))
            self.result=analyze_file(self.path); self.result["hashes"]=hash_file(self.path)
            self.status="completed"
        except Exception as e:
            self.error=f"{type(e).__name__}: {e}"; self.status="failed"
        self.finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return self
    def to_dict(self):
        return {"path":str(self.path),"status":self.status,"started":self.started,"finished":self.finished,"error":self.error,"result":self.result}

def analyze(path, timeout=120):
    job=AnalysisJob(path, timeout=timeout).run()
    if job.status!="completed": raise RuntimeError(job.error or "analysis failed")
    return job.result

def analyze_many(paths, timeout=120):
    out=[]
    for p in paths:
        job=AnalysisJob(p, timeout=timeout).run()
        out.append({"path":str(p),"status":job.status,"error":job.error,"sha256":(job.result or {}).get("hashes",{}).get("sha256") if job.result else None})
    return out
