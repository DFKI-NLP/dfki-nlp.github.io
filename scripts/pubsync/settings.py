"""Site-specific settings: the `site:` block in config/authors.yaml.

Everything that differs between websites using this tool (group name in news posts, repository,
branch, folder naming, project filter) lives there, so the code can be copied unchanged.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent / "config"

DEFAULTS = {
    "name": "DFKI-NLP",                                  # short name, e.g. in "Five papers by DFKI-NLP authors …"
    "researchers": "researchers in the DFKI-NLP group",  # "Five papers from <researchers> have been accepted …"
    "repo": "DFKI-NLP/dfki-nlp.github.io",               # GitHub owner/name
    "branch": "src",                                     # branch the website is built from
    "folder_style": "venue",                             # venue: hennig-emnlp2025-title; acl: hennig-etal-2025-title
    "require_projects": [],                              # only suggest papers whose acknowledgments name one of these
    "hugo": "",                                          # local Hugo command for the build check (only used by the skill)
}


@lru_cache(maxsize=1)
def site() -> dict:
    p = CONFIG / "authors.yaml"
    cfg = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (cfg.get("site") or {}).items() if v is not None})
    out["require_projects"] = list(out.get("require_projects") or [])
    return out
