"""Analysis Workspace: project management, history, per-project settings."""
from __future__ import annotations
import json, time
from pathlib import Path

class Workspace:
    def __init__(self, root):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        (self.root/"projects").mkdir(exist_ok=True)
        (self.root/"history").mkdir(exist_ok=True)
        (self.root/"out").mkdir(exist_ok=True)
    def create_project(self, name):
        safe = "".join(c for c in name if c.isalnum() or c in "-_").strip("-_") or "project"
        d = self.root/"projects"/safe
        for sub in ("inputs","out","reports"): (d/sub).mkdir(parents=True, exist_ok=True)
        meta = d/"project.json"
        if not meta.exists():
            meta.write_text(json.dumps({"name":safe,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),"settings":{}}, indent=2), encoding="utf-8")
        return d
    def list_projects(self):
        return sorted(p.name for p in (self.root/"projects").iterdir() if p.is_dir()) if (self.root/"projects").exists() else []
    def set_project_setting(self, project, key, value):
        d = self.root/"projects"/project; meta=d/"project.json"
        data = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {"name":project,"settings":{}}
        data.setdefault("settings",{})[key]=value; meta.write_text(json.dumps(data,indent=2), encoding="utf-8"); return data
    def get_project_setting(self, project, key, default=None):
        meta=self.root/"projects"/project/"project.json"
        if not meta.exists(): return default
        return json.loads(meta.read_text(encoding="utf-8")).get("settings",{}).get(key, default)
    def record_history(self, entry):
        entry=dict(entry); entry["timestamp"]=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        f=self.root/"history"/"history.jsonl"
        with f.open("a", encoding="utf-8") as fh: fh.write(json.dumps(entry)+"\n")
        return entry
    def history(self, limit=100):
        f=self.root/"history"/"history.jsonl"
        if not f.exists(): return []
        lines=f.read_text(encoding="utf-8").splitlines()[-limit:]
        return [json.loads(x) for x in lines if x.strip()]
