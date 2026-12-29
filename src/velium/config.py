"""Configuration loading for Velium (JSON file + environment overrides)."""
from __future__ import annotations
import json, os
from dataclasses import dataclass, field, asdict
from pathlib import Path

@dataclass
class VeliumConfig:
    tools_dir: str = "Tools"
    workspace_dir: str = "Workspace"
    projects_dir: str = "Projects"
    reports_dir: str = "Reports"
    analysis_timeout_seconds: int = 120
    max_file_size_bytes: int = 512 * 1024 * 1024
    ai_provider: str = "none"
    ai_model: str = ""
    tool_paths: dict = field(default_factory=dict)
    def to_dict(self): return asdict(self)

def load_config(path=None, env=None):
    env = os.environ if env is None else env
    cfg = VeliumConfig()
    p = Path(path) if path else None
    if p and p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        for k, v in data.items():
            if hasattr(cfg, k): setattr(cfg, k, v)
    # env overrides: VELIUM_TOOLS_DIR, VELIUM_WORKSPACE_DIR, VELIUM_AI_PROVIDER, VELIUM_AI_MODEL, VELIUM_TIMEOUT
    mapping = {"VELIUM_TOOLS_DIR":"tools_dir","VELIUM_WORKSPACE_DIR":"workspace_dir","VELIUM_AI_PROVIDER":"ai_provider","VELIUM_AI_MODEL":"ai_model"}
    for ek, attr in mapping.items():
        if env.get(ek): setattr(cfg, attr, env[ek])
    if env.get("VELIUM_TIMEOUT"):
        try: cfg.analysis_timeout_seconds = int(env["VELIUM_TIMEOUT"])
        except ValueError: pass
    return cfg
