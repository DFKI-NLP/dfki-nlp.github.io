"""Venue extraction: map a publication to an acronym + year (e.g. EMNLP 2026 -> key "emnlp", year 2026)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .model import Pub, slug


@dataclass
class Venue:
    key: str          # lowercase acronym, e.g. "emnlp"
    year: int
    short: str        # display acronym, e.g. "EMNLP"
    name: str = ""    # full name
    url: str = ""
    news: bool = True
    findings: bool = False
    workshop_of: str = ""

    @property
    def id(self) -> str:          # "emnlp-2026": news post folder name
        return f"{self.key}-{self.year}"

    @property
    def label(self) -> str:       # "EMNLP 2026"
        return f"{self.short} {self.year}"


class VenueResolver:
    def __init__(self, table: dict):
        self.table = {k.lower(): (v or {}) for k, v in table.items()}
        # acronym tokens to look for in booktitles, longest first ("aacl-ijcnlp" before "aacl")
        tokens = []
        for key, v in self.table.items():
            for tok in [v.get("short", key)] + v.get("aliases", []):
                if len(tok) >= 3 and v.get("match_acronym", True):  # "CL" etc. are too ambiguous
                    tokens.append((tok, key))
        self.tokens = sorted(tokens, key=lambda t: -len(t[0]))

    def _make(self, key: str, year: int, findings: bool = False, short: str | None = None,
              context: str = "") -> Venue:
        v = self.table.get(key, {})
        if not short and not v and context:
            # unknown venue: keep the acronym's spelling from the booktitle ("GeBNLP", not "GEBNLP")
            m = re.search(rf"(?<![A-Za-z]){re.escape(key)}(?![A-Za-z])", context, flags=re.I)
            short = m.group(0) if m else None
        return Venue(key=key, year=year, short=v.get("short", short or key.upper()),
                     name=v.get("name", ""), url=(v.get("url") or "").format(year=year),
                     news=v.get("news", True), findings=findings, workshop_of=v.get("workshop_of", ""))

    def _find_token(self, text: str) -> tuple[str, int] | None:
        """Earliest known acronym in text -> (key, position)."""
        best = None
        for tok, key in self.tokens:
            m = re.search(rf"(?<![A-Za-z0-9]){re.escape(tok)}(?![A-Za-z])", text, flags=re.I)
            if m and (best is None or m.start() < best[1]):
                best = (key, m.start())
        return best

    def resolve(self, pub: Pub) -> Venue | None:
        year = pub.year
        if pub.entry_type in ("phdthesis", "mastersthesis"):
            return Venue(key=pub.entry_type, year=year or 0, short="PhD thesis" if pub.entry_type == "phdthesis"
                         else "Master's thesis", name=pub.container, news=False)
        manual = pub.extra.get("venue")
        if manual:  # manual entry: "EMNLP 2026" or "emnlp"
            m = re.match(r"\s*([A-Za-z][\w-]*?)[\s-]*(\d{4})?\s*$", str(manual))
            if m:
                key = m.group(1).lower()
                findings = "findings" in f"{pub.container} {pub.extra.get('publication', '')}".lower()
                return self._make(key, int(m.group(2) or year or 0), findings=findings, short=m.group(1))
        # 1) ACL Anthology id, e.g. 2024.findings-emnlp.12, 2025.bionlp-1.3, 2023.acl-long.210
        if pub.anthology:
            m = re.match(r"(\d{4})\.(findings-)?([a-z0-9]+)(?:-[a-z0-9]+)?\.\d+$", pub.anthology)
            if m:
                key = m.group(3)
                key = {"cl": "cl", "tacl": "tacl"}.get(key, key)
                return self._make(key, int(m.group(1)), findings=bool(m.group(2)),
                                  context=f"{pub.container} {pub.venue_hint}")
        # 2) explicit venue string (OpenReview "EMNLP 2026 Main", journal/booktitle)
        for text in (pub.venue_hint, pub.container):
            if not text or text.lower() in ("arxiv", "corr"):
                continue
            hit = self._find_token(text)
            if hit:
                key = hit[0]
                findings = "findings" in text.lower()
                ym = re.search(r"(?:19|20)\d{2}", text[hit[1]:])
                return self._make(key, int(ym.group(0)) if ym else year, findings=findings)
            # full-name patterns
            for key, v in self.table.items():
                for pat in v.get("patterns", []):
                    if re.search(pat, text, flags=re.I):
                        return self._make(key, year, findings="findings" in text.lower())
            # unknown acronym in parentheses: "... Workshop on Foo (FooBar 2025)" / "(FooBar-2025)"
            m = re.search(r"\(([A-Z][A-Za-z0-9]{1,15})[\s-]?'?((?:19|20)?\d{2})\)", text)
            if m:
                y = int(m.group(2)) if len(m.group(2)) == 4 else 2000 + int(m.group(2))
                return self._make(m.group(1).lower(), y, short=m.group(1))
        # 3) preprints / unknown
        if pub.arxiv and (not pub.container or pub.container.lower() in ("arxiv", "corr")):
            return self._make("arxiv", year or 0)
        if pub.container:
            # unknown venue: acronym from the initials ("Journal of Medical Internet Research" -> jmir)
            head = re.split(r"[:(]|\d", pub.container)[0]
            words = [w for w in re.findall(r"[A-Za-z]+", head) if w.lower() not in _STOP]
            acr = "".join(w[0] for w in words)[:8].lower() or slug(pub.container)[:20]
            return Venue(key=acr, year=year or 0, short=acr.upper(), name=pub.container, news=False)
        return None


_STOP = {"of", "the", "on", "and", "for", "in", "at", "a", "an", "to", "proceedings", "workshop"}
