"""Publication sources. Each source returns `Pub` records for one author profile.

Order (= priority when the same paper is found in several places):
manual, acl, dblp, scholar, semanticscholar, openreview, orcid, dfki, arxiv
"""
from __future__ import annotations

import html
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import unquote

from .net import BROWSER_UA, Http, Unavailable
from .model import Pub, delatex, flip_name, parse_bib, pub_from_bib


class Ctx:
    def __init__(self, http: Http, since: int):
        self.http = http
        self.since = since
        self.notes: list[str] = []
        self._or_token: str | None = None
        self.summarizer = None          # llm.Summarizer, set by the pipeline
        self.summaries_missing = 0      # papers that wanted a Claude summary but got none


# --------------------------------------------------------------------------- ACL Anthology

def anthology_pub(ctx: Ctx, anth_id: str, source: str = "acl") -> Pub | None:
    raw = ctx.http.get(f"https://aclanthology.org/{anth_id}.bib", allow_404=True)
    if not raw:
        return None
    entries = parse_bib(raw)
    if not entries:
        return None
    pub = pub_from_bib(entries[0], raw, source)
    pub.anthology = anth_id
    pub.url = f"https://aclanthology.org/{anth_id}/"
    pub.pdf = f"https://aclanthology.org/{anth_id}.pdf"
    return pub


def src_acl(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    page = ctx.http.get(f"https://aclanthology.org/people/{ident}/")
    ids = list(dict.fromkeys(re.findall(r'href="?/(\d{4}\.[a-z0-9-]+\.\d+)/"?', page)))
    out = []
    for anth_id in ids:
        if int(anth_id[:4]) < ctx.since or anth_id.endswith(".0"):  # .0 = volume front matter
            continue
        pub = anthology_pub(ctx, anth_id)
        if pub:
            out.append(pub)
    return out


# --------------------------------------------------------------------------- DBLP

def src_dblp(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    xml = ctx.http.get(f"https://dblp.org/pid/{ident}.xml")
    root = ET.fromstring(xml)
    out = []
    for r in root.findall("r"):
        if not len(r):
            continue
        rec = r[0]
        if rec.tag in ("proceedings", "www", "data"):  # editorships, homepages, datasets
            continue
        year = int(rec.findtext("year") or 0)
        if year < ctx.since:
            continue
        title = "".join(rec.find("title").itertext()).strip().rstrip(".") if rec.find("title") is not None else ""
        container = rec.findtext("booktitle") or rec.findtext("journal") or ""
        pub = Pub(
            title=title,
            authors=[flip_name(e.text or "") for e in rec.findall("author")],
            year=year,
            entry_type={"article": "article", "inproceedings": "inproceedings", "incollection": "incollection",
                        "phdthesis": "phdthesis", "mastersthesis": "mastersthesis"}.get(rec.tag, "misc"),
            container=container,
            dblp=rec.get("key", ""),
            bib_url=f"https://dblp.org/rec/{rec.get('key')}.bib?param=1",
            sources=["dblp"],
        )
        for ee in rec.findall("ee"):
            link = ee.text or ""
            if "doi.org/" in link:
                pub.doi = pub.doi or link.split("doi.org/", 1)[1]
            m = re.search(r"aclanthology\.org/(\d{4}\.[a-z0-9-]+\.\d+)", link)
            if m:
                pub.anthology = m.group(1)
            m = re.search(r"arxiv\.org/abs/([0-9.]+)", link)
            if m:
                pub.arxiv = m.group(1)
            m = re.search(r"openreview\.net/forum\?id=([\w-]+)", link)
            if m:
                pub.openreview = m.group(1)
            if not pub.url:
                pub.url = link
        if container == "CoRR" or rec.get("publtype") == "informal":
            pub.preliminary = True
            pub.entry_type = "misc"
            m = re.search(r"abs/([0-9.]+)", rec.findtext("volume") or "")
            pub.arxiv = pub.arxiv or (m.group(1) if m else "")
        out.append(pub)
    return out


# --------------------------------------------------------------------------- Google Scholar

def src_scholar(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    """Detection only: Scholar has no API, truncates author lists and offers no BibTeX without
    JavaScript. Papers seen *only* here are reported for manual follow-up, never auto-imported."""
    page = ctx.http.get("https://scholar.google.com/citations",
                        params={"user": ident, "hl": "en", "sortby": "pubdate", "pagesize": "100"},
                        headers={"User-Agent": BROWSER_UA})
    out = []
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, flags=re.S):
        t = re.search(r'class="gsc_a_at"[^>]*>(.*?)</a>', row, flags=re.S)
        grays = re.findall(r'<div class="gs_gray">(.*?)</div>', row, flags=re.S)
        y = re.search(r'gsc_a_h gsc_a_hc gs_ibl">(\d{4})', row)
        if not t or not y or int(y.group(1)) < ctx.since:
            continue
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        pub = Pub(title=clean(t.group(1)), year=int(y.group(1)),
                  authors=[x.strip() for x in clean(grays[0]).split(",")] if grays else [],
                  container=clean(grays[1]) if len(grays) > 1 else "",
                  # no url: the profile URL is not the paper's, and would leak into merged records
                  detect_only=True, sources=["scholar"])
        out.append(pub)
    return out


# --------------------------------------------------------------------------- Semantic Scholar

S2_API = "https://api.semanticscholar.org/graph/v1"
S2_FIELDS = "title,authors,year,venue,publicationDate,externalIds,abstract,openAccessPdf,publicationTypes,journal"


def _s2_headers() -> dict:
    key = os.environ.get("S2_API_KEY")
    return {"x-api-key": key} if key else {}


def src_semanticscholar(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    # merged S2 author records keep their old id, but /papers only answers for the current one
    author = ctx.http.get(f"{S2_API}/author/{ident}", params={"fields": "name"}, headers=_s2_headers(), as_json=True)
    aid = author.get("authorId") or ident
    data = ctx.http.get(f"{S2_API}/author/{aid}/papers", params={"fields": S2_FIELDS, "limit": "1000"},
                        headers=_s2_headers(), as_json=True)
    out = []
    for p in data.get("data", []):
        if (p.get("year") or 0) < ctx.since or not p.get("title"):
            continue
        ext = p.get("externalIds") or {}
        doi = ext.get("DOI") or ""
        arxiv = ext.get("ArXiv") or ""
        pub = None
        if ext.get("ACL"):
            pub = anthology_pub(ctx, ext["ACL"], "semanticscholar")
        elif doi and not doi.lower().startswith("10.48550/"):
            pub = doi_pub(ctx, doi, "semanticscholar")
        if pub is None:  # arXiv-only, or no resolvable DOI: build the record from S2's metadata
            date = p.get("publicationDate") or ""
            venue = p.get("venue") or (p.get("journal") or {}).get("name") or ""
            only_arxiv = bool(arxiv) and venue.lower() in ("", "arxiv", "arxiv.org")
            pub = Pub(title=p["title"].strip(), authors=[x.get("name", "") for x in p.get("authors") or []],
                      year=p.get("year"), month=int(date[5:7]) if len(date) >= 7 else None,
                      container="arXiv" if only_arxiv else venue, doi=doi if not only_arxiv else "",
                      entry_type="misc" if only_arxiv else
                      ("article" if "JournalArticle" in (p.get("publicationTypes") or []) and not
                       "Conference" in (p.get("publicationTypes") or []) else "inproceedings"),
                      url=f"https://www.semanticscholar.org/paper/{p['paperId']}",
                      preliminary=only_arxiv, sources=["semanticscholar"])
        pub.arxiv = pub.arxiv or arxiv
        pub.abstract = pub.abstract or (p.get("abstract") or "")
        pub.pdf = pub.pdf or ((p.get("openAccessPdf") or {}).get("url") or "")
        out.append(pub)
    return out


# --------------------------------------------------------------------------- OpenReview

OR_API = "https://api2.openreview.net"
OR_SKIP_VENUE = re.compile(r"submitted to|withdrawn|reject|desk|under review|ARR|anonymous", re.I)


def openreview_token(ctx: Ctx) -> str:
    if ctx._or_token:
        return ctx._or_token
    user, pw = os.environ.get("OPENREVIEW_USERNAME"), os.environ.get("OPENREVIEW_PASSWORD")
    if not (user and pw):
        raise Unavailable("OpenReview API requires login: set OPENREVIEW_USERNAME / OPENREVIEW_PASSWORD")
    resp = ctx.http.post(f"{OR_API}/login", json_body={"id": user, "password": pw}, as_json=True)
    ctx._or_token = resp["token"]
    return ctx._or_token


def _orv(content: dict, key: str):
    v = content.get(key)
    return v.get("value") if isinstance(v, dict) else v


def src_openreview(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    token = openreview_token(ctx)
    data = ctx.http.get(f"{OR_API}/notes", params={"content.authorids": ident, "limit": "1000"},
                        headers={"Authorization": f"Bearer {token}"}, as_json=True)
    out = []
    for n in data.get("notes", []):
        c = n.get("content", {})
        venue = _orv(c, "venue") or ""
        if not venue or OR_SKIP_VENUE.search(venue):
            continue  # not (yet) accepted, or not public
        ts = n.get("pdate") or n.get("odate") or n.get("cdate") or 0
        dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc) if ts else None
        if not dt or dt.year < ctx.since:
            continue
        pdf = _orv(c, "pdf") or ""
        pub = Pub(title=(_orv(c, "title") or "").strip(),
                  authors=list(_orv(c, "authors") or []),
                  year=dt.year, month=dt.month,
                  abstract=(_orv(c, "abstract") or "").strip(),
                  openreview=n.get("forum") or n["id"],
                  url=f"https://openreview.net/forum?id={n.get('forum') or n['id']}",
                  pdf=f"https://openreview.net{pdf}" if pdf.startswith("/") else pdf,
                  venue_hint=venue, sources=["openreview"])
        raw = _orv(c, "_bibtex") or ""
        entries = parse_bib(raw) if raw else []
        if entries:
            b = pub_from_bib(entries[0], raw, "openreview")
            pub.entry_type, pub.container, pub.bibtex = b.entry_type, b.container, raw
            pub.year = b.year or pub.year
        out.append(pub)
    return out


# --------------------------------------------------------------------------- ORCID

def doi_pub(ctx: Ctx, doi: str, source: str) -> Pub | None:
    """Resolve a DOI to a record: ACL DOIs via the Anthology, everything else via content negotiation."""
    m = re.match(r"10\.18653/v1/(.+)$", doi, flags=re.I)
    if m:
        return anthology_pub(ctx, m.group(1), source)
    try:  # some DOI registries (e.g. JaLC) don't support BibTeX content negotiation
        raw = ctx.http.get(f"https://doi.org/{doi}", headers={"Accept": "application/x-bibtex"}, allow_404=True)
        entries = parse_bib(raw) if raw else []
    except Exception:
        return None
    if not entries:
        return None
    pub = pub_from_bib(entries[0], raw, source)
    pub.doi = pub.doi or doi
    return pub


def src_orcid(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    data = ctx.http.get(f"https://pub.orcid.org/v3.0/{ident}/works",
                        headers={"Accept": "application/json"}, as_json=True)
    out = []
    for g in data.get("group", []):
        s = g["work-summary"][0]
        year = int(((s.get("publication-date") or {}).get("year") or {}).get("value") or 0)
        if year < ctx.since:
            continue
        ids = {e["external-id-type"]: e["external-id-value"]
               for e in (s.get("external-ids") or {}).get("external-id", [])}
        title = ((s.get("title") or {}).get("title") or {}).get("value", "")
        journal = ((s.get("journal-title") or {}).get("value") or "")
        wtype = s.get("type", "")
        if wtype == "preprint" and not ids.get("arxiv") and "arxiv" not in ids.get("doi", "").lower():
            # non-arXiv preprint servers (JMIR, SSRN, ...): the published version is listed separately
            continue
        pub = None
        links = " ".join([ids.get("uri", ""), ((s.get("url") or {}).get("value") or "")])
        m = re.search(r"aclanthology\.org/(\d{4}\.[a-z0-9-]+\.\d+)", links)
        if m:
            pub = anthology_pub(ctx, m.group(1), "orcid")
        elif ids.get("doi"):
            pub = doi_pub(ctx, ids["doi"], "orcid")
        if pub is not None:
            pub.title = pub.title or title
            pub.container = pub.container or journal
            if wtype == "dissertation-thesis":
                pub.entry_type = "phdthesis"
                pub.container = pub.container or journal
        if pub is None:
            # no resolvable DOI: we know title/venue but not the authors
            pub = Pub(title=title, year=year, container=journal,
                      arxiv=ids.get("arxiv", ""), detect_only=not ids.get("arxiv"), sources=["orcid"])
            url = (s.get("url") or {}).get("value")
            if url:
                pub.url = url
        if wtype == "preprint" or (pub.doi or "").lower().startswith("10.48550/"):
            pub.preliminary = True
        out.append(pub)
    return out


# --------------------------------------------------------------------------- DFKI

def src_dfki(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    # www.dfki.de sits behind a Cloudflare bot check that blocks non-browser clients, so there is
    # no stable way to read the per-person publication list. We still try once so that the report
    # tells you if this changes.
    url = ident if ident.startswith("http") else f"https://www.dfki.de/web/ueber-uns/mitarbeiter/person/{ident}"
    ctx.http.get(url, headers={"User-Agent": BROWSER_UA})
    raise Unavailable("DFKI page reachable, but no parser is implemented yet (page structure unknown)")


# --------------------------------------------------------------------------- arXiv

ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def parse_arxiv_feed(xml: str) -> list[Pub]:
    root = ET.fromstring(xml)
    out = []
    for e in root.findall("a:entry", ATOM):
        abs_url = e.findtext("a:id", "", ATOM)
        m = re.search(r"abs/([^v]+)(v\d+)?$", abs_url)
        if not m:
            continue
        aid = m.group(1)
        published = e.findtext("a:published", "", ATOM)
        pub = Pub(title=re.sub(r"\s+", " ", e.findtext("a:title", "", ATOM)).strip(),
                  authors=[x.findtext("a:name", "", ATOM) for x in e.findall("a:author", ATOM)],
                  year=int(published[:4]), month=int(published[5:7]), day=int(published[8:10]),
                  abstract=re.sub(r"\s+", " ", e.findtext("a:summary", "", ATOM)).strip(),
                  arxiv=aid, entry_type="misc", container="arXiv",
                  url=f"https://arxiv.org/abs/{aid}", pdf=f"https://arxiv.org/pdf/{aid}",
                  preliminary=True, sources=["arxiv"])
        pub.extra["arxiv_journal_ref"] = e.findtext("arxiv:journal_ref", "", ATOM)
        out.append(pub)
    return out


def src_arxiv(ctx: Ctx, slug: str, a: dict, ident: str) -> list[Pub]:
    # arXiv has no stable author ids; `ident` is a name ("Leonhard Hennig"). Name hits are only
    # accepted later if they share a co-author with the group (see pipeline.confirm_name_hits).
    xml = ctx.http.get("https://export.arxiv.org/api/query",
                       params={"search_query": f'au:"{ident}"', "sortBy": "submittedDate",
                               "sortOrder": "descending", "max_results": "50"})
    return [p for p in parse_arxiv_feed(xml) if p.year and p.year >= ctx.since]


def arxiv_by_id(ctx: Ctx, aid: str) -> Pub | None:
    xml = ctx.http.get("https://export.arxiv.org/api/query", params={"id_list": aid})
    pubs = parse_arxiv_feed(xml)
    return pubs[0] if pubs else None


def arxiv_by_title(ctx: Ctx, title: str) -> Pub | None:
    words = re.sub(r"[^\w\s]", " ", title).split()
    xml = ctx.http.get("https://export.arxiv.org/api/query",
                       params={"search_query": "ti:" + " AND ti:".join(words[:12]), "max_results": "5"})
    from .model import titles_match
    return next((p for p in parse_arxiv_feed(xml) if titles_match(p.title, title)), None)


# --------------------------------------------------------------------------- profile URLs -> ids

PROFILE_URL = {
    "acl": r"aclanthology\.org/people/(.+?)/?$",
    "dblp": r"dblp\.(?:org|uni-trier\.de)/pid/(.+?)(?:\.html|\.xml)?/?$",
    "scholar": r"[?&]user=([\w-]+)",
    "openreview": r"[?&]id=(~[^&#]+)",
    "semanticscholar": r"semanticscholar\.org/author/(?:[^/]+/)?(\d+)",
    "orcid": r"orcid\.org/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])",
}


def profile_id(source: str, value: str) -> str:
    """authors.yaml accepts either the id or the full profile URL (copied from the browser)."""
    value = unquote(str(value).strip())   # "%7ELeonhard_Hennig1" -> "~Leonhard_Hennig1"
    if value.startswith("http") and source in PROFILE_URL:
        m = re.search(PROFILE_URL[source], value)
        if not m:
            raise ValueError(f"cannot read a {source} id from {value}")
        return m.group(1)
    return value


# --------------------------------------------------------------------------- registry

SOURCES: dict[str, Callable[[Ctx, str, dict, str], list[Pub]]] = {
    "acl": src_acl,
    "dblp": src_dblp,
    "scholar": src_scholar,
    "semanticscholar": src_semanticscholar,
    "openreview": src_openreview,
    "orcid": src_orcid,
    "dfki": src_dfki,
    "arxiv": src_arxiv,
}
NAME_SEARCH_SOURCES = {"arxiv"}  # hits need co-author confirmation
