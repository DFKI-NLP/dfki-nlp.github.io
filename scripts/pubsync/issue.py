"""The candidates issue: render a GitHub task list of found publications, and read the ticks back."""
from __future__ import annotations

import re
from datetime import date

from .model import Pub, cid
from .settings import site

MARKER = "<!-- pubsync:candidates -->"
LINE = re.compile(r"^\s*[-*] \[([ xX])\] .*?<!-- pubsync:(new|scholar)=([0-9a-f]{10}) -->", flags=re.M)
MAX_BODY = 60_000  # GitHub limit is 65536 characters


def _authors(pub: Pub) -> str:
    names = pub.authors[:6]
    return ", ".join(names) + (", …" if len(pub.authors) > 6 else "")


def _links(pub: Pub) -> str:
    links = []
    if pub.anthology:
        links.append(f"[ACL Anthology](https://aclanthology.org/{pub.anthology}/)")
    if pub.openreview:
        links.append(f"[OpenReview](https://openreview.net/forum?id={pub.openreview})")
    if pub.arxiv:
        links.append(f"[arXiv](https://arxiv.org/abs/{pub.arxiv})")
    if pub.doi and not pub.doi.lower().startswith("10.48550/"):
        links.append(f"[DOI](https://doi.org/{pub.doi})")
    if not links and pub.url:
        links.append(f"[link]({pub.url})")
    return " · ".join(links)


def _candidate(pub: Pub) -> list[str]:
    out = []
    venue = pub.extra.get("_venue")
    vtxt = f"*{venue.label}*" if venue else "*venue unknown*"
    if venue and venue.findings:
        vtxt = f"*Findings of {venue.label}*"
    if pub.preliminary:
        vtxt += " (preprint)"
    out.append(f"- [ ] **{pub.title}** ({pub.year or '?'}) <!-- pubsync:new={cid(pub.title)} -->")
    detail = f"{_authors(pub)} · {vtxt}"
    if pub.container and venue and pub.container != venue.label:
        detail += f" – {pub.container}"
    detail += f" · via {', '.join(pub.sources)}"
    if _links(pub):
        detail += f" · {_links(pub)}"
    out.append(f"  {detail}")
    sug = pub.extra.get("_suggestion")
    chosen = ", ".join(sug.projects) if sug and sug.projects else "–"
    why = "" if sug and sug.has_pdf else " (no PDF found, please check)"
    out.append(f"  Projects: {chosen}{why}")
    if sug and sug.unknown:
        out.append(f"  <sub>Acknowledgments also name (no project tag yet): {', '.join(sug.unknown)}</sub>")
    return out


def render(rep, since: int, projects_available: list[str] | None = None) -> str:
    projects_available = projects_available or []
    today = date.today()
    out = [MARKER, f"## Publication candidates – {today:%B %Y}", "",
           f"Publications since {since} found on the authors' profiles that are not on the website yet.", "",
           "**Tick the publications to add, then comment `/import`.** "
           "The import opens a pull request with the publication pages and news posts for review. "
           "Unticked publications are added to `scripts/pubsync/config/ignore.yaml` and won't be suggested again.", "",
           "**Project tags:** each paper has a `Projects:` line, pre-filled from the projects its acknowledgments "
           "name. To change it, edit the issue and change the line (comma-separated tags, or `–` for none). "
           "Known tags (project pages and `scripts/pubsync/config/projects.yaml`): " + ", ".join(f"`{p}`" for p in projects_available) + ".", ""]

    required = site()["require_projects"]
    main = [p for p in rep.candidates if not p.extra.get("_unfunded")]
    other = [p for p in rep.candidates if p.extra.get("_unfunded")]
    out.append(f"### New publications ({len(main)})")
    if required:
        out += [f"Only papers whose acknowledgments name {' / '.join(required)}, or that have no PDF to check "
                "(marked below; please decide).", ""]
    if not main:
        out.append("None.")
    for pub in main:
        out += _candidate(pub)
    out.append("")
    if other:
        out += [f"<details><summary>Acknowledgments don't name {' / '.join(required)} ({len(other)}): "
                "tick only to import one anyway; unticked ones won't be suggested again</summary>", ""]
        for pub in other:
            out += _candidate(pub)
        out += ["", "</details>", ""]

    if rep.pending:
        out += ["### Applied automatically on import", ""]
        out += [f"- {p}" for p in rep.pending]
        out.append("")

    if rep.scholar_only:
        out += ["### Only listed on Google Scholar", "",
                "These can't be imported automatically (no BibTeX, shortened author lists). To add one, put it "
                "into `scripts/pubsync/config/manual.yaml`. **Tick an entry to stop it from being reported.**", "",
                f"<details><summary>{len(rep.scholar_only)} entries</summary>", ""]
        for pub in rep.scholar_only:
            out.append(f"- [ ] {pub.title} ({pub.year or '?'}) – {pub.container or '?'}"
                       f" <!-- pubsync:scholar={cid(pub.title)} -->")
        out += ["", "</details>", ""]

    if rep.rejected:
        out += ["<details><summary>Skipped: no tracked author in the author list "
                f"({len(rep.rejected)})</summary>", ""]
        out += [f"- {r}" for r in rep.rejected]
        out += ["", "</details>", ""]

    if rep.source_errors:
        out += ["<details><summary>Source problems</summary>", ""]
        out += [f"- {e}" for e in rep.source_errors]
        out += ["", "</details>", ""]

    body = "\n".join(out)
    if len(body) > MAX_BODY:  # keep the checkboxes, drop the informational tail
        body = body[:MAX_BODY].rsplit("\n", 1)[0] + "\n\n*(list truncated)*\n"
    return body


def has_work(rep) -> bool:
    return bool(rep.candidates or rep.pending or rep.scholar_only)


def parse(body: str) -> dict[tuple[str, str], bool]:
    """{(kind, id): ticked} for every checkbox in the issue body."""
    return {(kind, ident): mark.lower() == "x" for mark, kind, ident in LINE.findall(body or "")}


def approver_from_issue(body: str):
    marks = parse(body)

    def approve(kind: str, pub: Pub) -> str:
        ticked = marks.get((kind, cid(pub.title)))
        if kind == "new":
            if ticked is None:
                return "no"        # found after the issue was created: suggested again next month
            return "yes" if ticked else "ignore"
        return "ignore" if ticked else "no"   # scholar: ticked = stop reporting
    return approve


PROJECTS_LINE = re.compile(r"^\s+\**Projects:?\**\s*(.*)$")


def projects_from_issue(body: str) -> dict[str, list[str]]:
    """{paper id: [project folders]} from the `Projects:` lines under the new-publication checkboxes."""
    out: dict[str, list[str]] = {}
    current = None
    for line in (body or "").splitlines():
        m = LINE.match(line)
        if m:
            current = m.group(3) if m.group(2) == "new" else None
            continue
        if re.match(r"^\s*[-*] ", line) or line.startswith("#"):
            current = None
            continue
        m = PROJECTS_LINE.match(line)
        if m and current:
            value = re.sub(r"\([^)]*\)", "", m.group(1)).replace("`", "")
            parts = [v.strip(" *_") for v in re.split(r"[,;]", value)]
            out[current] = [v for v in parts if v and v not in ("–", "-", "—", "none")]
    return out
