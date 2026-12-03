"""Settings: the `site:` block in config/authors.yaml (committed), and the local `.env` file in the
repository root (not committed; see `.env.example`) for machine-specific values and API credentials.

Everything that differs between websites using this tool (group name in news posts, repository,
branch, folder naming, project filter) lives in the `site:` block, so the code can be copied unchanged.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent / "config"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

DEFAULTS = {
    "name": "DFKI-NLP",                                  # short name, e.g. in "Five papers by DFKI-NLP authors …"
    "researchers": "researchers in the DFKI-NLP group",  # "Five papers from <researchers> have been accepted …"
    "repo": "DFKI-NLP/dfki-nlp.github.io",               # GitHub owner/name
    "branch": "src",                                     # branch the website is built from
    "folder_style": "venue",                             # venue: hennig-emnlp2025-title; acl: hennig-etal-2025-title
    "require_projects": [],                              # only suggest papers whose acknowledgments name one of these
}


@lru_cache(maxsize=1)
def site() -> dict:
    p = CONFIG / "authors.yaml"
    cfg = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (cfg.get("site") or {}).items() if v is not None})
    out["require_projects"] = list(out.get("require_projects") or [])
    return out


def load_env(path: Path = ENV_FILE) -> None:
    """Read KEY=value lines from .env into the environment. Variables that are already set (e.g. GitHub
    secrets in the workflows) win; empty values are skipped."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif value.startswith("#"):
            value = ""                                   # KEY=   # comment
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()     # KEY=value  # comment
        if key and value and key not in os.environ:
            os.environ[key] = value
