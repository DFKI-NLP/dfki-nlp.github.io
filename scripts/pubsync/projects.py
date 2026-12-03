"""Suggest project tags for a paper from the acknowledgments / funding statement in its PDF.

Projects are the folders in content/project/. config/projects.yaml lists, per project, the names and
grant numbers that identify it in an acknowledgment ("… funded by the BMFTR as part of TRAILS
(01IW24005)"). Only the acknowledgment / funding passages are searched, not the whole paper, so that
e.g. a "BIFOLD" affiliation does not count as project funding.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

# headings / sentences that start an acknowledgment or funding passage
_ACK_START = re.compile(
    r"\b(?:acknowledge?ments?|funding(?: information| statement)?|financial support|danksagung)\b"
    r"|\bthis (?:work|research|project|study|paper|publication) (?:was|is|has been|were) "
    r"(?:\w+ )?(?:funded|supported|financed)", flags=re.I)
_WINDOW = 1200          # characters after each start
_GRANT = re.compile(r"\b(?:\d{2}[A-Z]{1,4}\d{4,6}[A-Z]?|[A-Z]{2,}\d{2}[A-Z])\b")   # 01IW24005, 21IVP056C, BIFOLD24B
_PROJECT_NAME = re.compile(
    r"\b(?:projects?|Projekts?|initiative|program(?:me)?)\s+[“\"']?([A-Z][A-Za-z0-9]*(?:[-–][A-Za-z0-9]+)*)"
    r"|\bas part of (?:the )?[“\"']?([A-Z][A-Za-z0-9]*(?:[-–][A-Za-z0-9]+)*)")
_NAME_WITH_GRANT = re.compile(
    r"\b([A-Za-z][A-Za-z0-9]*(?:[-–][A-Za-z0-9]+)*)\s*\((?:(?:grant|funding code|FKZ)[^)0-9]{0,20})?"
    r"(\d{2}[A-Z]{1,4}\d{4,6}[A-Z]?)\)")
_NOT_NAMES = {"The", "This", "These", "Our", "We", "In", "German", "Federal", "European", "National", "Grant",
              "Number", "No", "Project", "Research", "Foundation", "Ministry", "Program", "Programme", "DFG"}


@dataclass
class Suggestion:
    projects: list[str] = field(default_factory=list)   # project folders found
    unknown: list[str] = field(default_factory=list)    # project names / grant numbers without a project page
    evidence: str = ""                                   # the acknowledgment passage (shortened)
    has_pdf: bool = False


def pdf_text(pdf: bytes, max_pages: int = 60) -> str:
    """Text of the PDF with hyphenated line breaks joined. Long documents (theses): first and last pages."""
    import logging
    from pypdf import PdfReader
    logging.getLogger("pypdf").setLevel(logging.ERROR)   # font / encoding warnings are irrelevant here
    reader = PdfReader(io.BytesIO(pdf))
    pages = list(reader.pages)
    if len(pages) > max_pages:
        pages = pages[:25] + pages[-25:]
    text = "\n".join((p.extract_text() or "") for p in pages)
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)     # "acknowl-\nedgments" -> "acknowledgments"
    return re.sub(r"\s+", " ", text)


def acknowledgment_passages(text: str) -> list[str]:
    spans: list[list[int]] = []
    for m in _ACK_START.finditer(text):
        start, end = m.start(), min(len(text), m.start() + _WINDOW)
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    return [text[a:b] for a, b in spans]


class ProjectMatcher:
    def __init__(self, config: dict, project_dir: Path):
        self.pages = {d.name for d in project_dir.iterdir() if (d / "index.md").exists()} if project_dir.exists() else set()
        self.rules: dict[str, tuple[list[re.Pattern], list[str]]] = {}
        for folder, spec in (config or {}).items():
            spec = spec or {}
            names = [str(n) for n in (spec.get("names") or [folder])]
            pats = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(n)}(?![a-z])") for n in names]  # case-sensitive
            grants = [re.sub(r"\s+", "", str(g)) for g in spec.get("grants") or []]
            self.rules[folder] = (pats, grants)
        self.known = self.pages | set(self.rules)      # valid tags: project pages + configured projects

    def match(self, passages: list[str]) -> Suggestion:
        joined = " … ".join(passages)
        compact = re.sub(r"\s+", "", joined)
        found = [f for f, (pats, grants) in self.rules.items()
                 if any(p.search(joined) for p in pats)
                 or any(re.search(rf"(?<![0-9]){re.escape(g)}(?![0-9])", compact) for g in grants)]
        # names/grants in the passage that no project accounts for
        claimed = set()
        for f in found:
            pats, grants = self.rules[f]
            for p in pats:
                claimed |= {m.group(0) for m in p.finditer(joined)}
            claimed |= set(grants)
        unknown: list[str] = []
        known_name = lambda n: n in claimed or any(p.search(n) for pats, _ in self.rules.values() for p in pats)
        # "KIBATIN (16SV9040)", "PRIMA-AI (01GP2202)": name directly followed by a grant number
        for m in _NAME_WITH_GRANT.finditer(joined):
            name, grant = m.group(1), m.group(2)
            if name.islower() or name in _NOT_NAMES:   # "… project (01IS24057A)": no name given
                continue
            if not known_name(name) and grant not in claimed:
                unknown.append(f"{name} ({grant})")
                claimed |= {name, grant}
        for m in _PROJECT_NAME.finditer(joined):
            name = (m.group(1) or m.group(2) or "").strip("“\"'")
            if len(name) >= 3 and name not in _NOT_NAMES and not known_name(name):
                unknown.append(name)
                claimed.add(name)
        for g in _GRANT.findall(joined):
            if g not in claimed and not any(g.startswith(c) or c.startswith(g) for c in claimed):
                unknown.append(g)
        evidence = passages[0][:300].strip() + ("…" if passages and len(passages[0]) > 300 else "") if passages else ""
        return Suggestion(projects=found, unknown=list(dict.fromkeys(unknown)), evidence=evidence, has_pdf=True)

    def suggest(self, pdf: bytes | None) -> Suggestion:
        if not pdf:
            return Suggestion()
        try:
            passages = acknowledgment_passages(pdf_text(pdf))
        except Exception:
            return Suggestion(has_pdf=True)
        return self.match(passages) if passages else Suggestion(has_pdf=True)


def pdf_url(pub) -> str:
    """Best PDF URL for a record (Pub) without network lookups."""
    if pub.pdf:
        return pub.pdf
    if pub.anthology:
        return f"https://aclanthology.org/{pub.anthology}.pdf"
    if pub.arxiv:
        return f"https://arxiv.org/pdf/{pub.arxiv}"
    if pub.openreview:
        return f"https://openreview.net/pdf?id={pub.openreview}"
    return ""
