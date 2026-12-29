"""AI integration: provider-independent adapters + 4 specialized roles.
Default provider 'none' produces evidence-based local summaries only —
no fabricated findings. External providers are opt-in via config/env."""
from __future__ import annotations
import json, os, urllib.request

ROLES = {
    "architect": "Explains binary structures and organizes findings.",
    "researcher": "Explains recovered pseudocode/strings and unusual patterns.",
    "auditor": "Reviews for insecure patterns visible in evidence (imports/strings).",
    "reporter": "Produces structured technical reports from evidence.",
}

class NoAIProvider:
    name="none"
    def complete(self, role, evidence: dict):
        # Deterministic, evidence-only summaries.
        fmt=evidence.get("format","Unknown"); arch=evidence.get("architecture","unknown")
        secs=[s.get("name") for s in evidence.get("sections",[])][:20]
        imps=evidence.get("imports",[])[:20]
        hints=evidence.get("hints",[])
        if role=="architect":
            return f"Format {fmt} ({arch}); sections: {', '.join(secs) or 'none parsed'}."
        if role=="researcher":
            strs=[s.get("value","") for s in evidence.get("strings",[])][:10]
            return f"Sample strings: {strs}; hints: {hints or 'none'}."
        if role=="auditor":
            risky=[i for i in imps if any(k in i.lower() for k in ("virtualalloc","writeprocessmemory","createprocess","shell","socket","wininet","urldownload"))]
            return ("Imports to review: "+", ".join(risky)) if risky else "No high-risk imports in evidence list (review manually)."
        if role=="reporter":
            return f"# Report\nFormat: {fmt}\nArchitecture: {arch}\nSections: {len(evidence.get('sections',[]))}\nImports: {len(imps)}\n"
        return "No summary available."

class HTTPJSONProvider:
    """Generic OpenAI-compatible chat completions adapter (opt-in).
    Requires VELIUM_AI_BASE_URL / VELIUM_AI_API_KEY / VELIUM_AI_MODEL env or config."""
    name="http-json"
    def __init__(self, base_url=None, api_key=None, model=None, timeout=60):
        self.base_url=(base_url or os.environ.get("VELIUM_AI_BASE_URL","")).rstrip("/")
        self.api_key=api_key or os.environ.get("VELIUM_AI_API_KEY","")
        self.model=model or os.environ.get("VELIUM_AI_MODEL","")
        self.timeout=timeout
    def complete(self, role, evidence: dict):
        if not self.base_url or not self.model:
            return "[AI provider not configured: set VELIUM_AI_BASE_URL and VELIUM_AI_MODEL] " + NoAIProvider().complete(role, evidence)
        prompt = f"Role: {role} ({ROLES.get(role,'')}). Use ONLY this evidence, do not invent facts:\n{json.dumps(evidence, default=str)[:8000]}"
        body=json.dumps({"model":self.model,"messages":[{"role":"system","content":"You are a reverse-engineering assistant. Never fabricate results."},{"role":"user","content":prompt}]}).encode()
        req=urllib.request.Request(self.base_url+"/chat/completions", data=body, headers={"Content-Type":"application/json", **({"Authorization":f"Bearer {self.api_key}"} if self.api_key else {})})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data=json.loads(r.read().decode("utf-8","replace"))
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            return f"[AI provider error: {e}] " + NoAIProvider().complete(role, evidence)

def get_provider(config=None):
    name=getattr(config,"ai_provider","none") if config else "none"
    if name in ("http-json","http","openai-compatible"):
        return HTTPJSONProvider(model=getattr(config,"ai_model",None) or None)
    return NoAIProvider()

def run_role(role, evidence, config=None):
    if role not in ROLES: raise ValueError(f"unknown role: {role} (choose {sorted(ROLES)})")
    return {"role": role, "provider": get_provider(config).name, "summary": get_provider(config).complete(role, evidence)}
