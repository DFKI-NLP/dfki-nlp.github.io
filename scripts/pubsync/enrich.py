"""Fill in missing BibTeX, abstracts, PDF and arXiv links for a merged record."""
from __future__ import annotations

import html
import re

from .net import Blocked, Unavailable
from .model import Pub, parse_bib, pub_from_bib, titles_match
from .sources import Ctx, _s2_headers, arxiv_by_id, arxiv_by_title


def _anthology_abstract(ctx: Ctx, anth_id: str) -> str:
    page = ctx.http.get(f"https://aclanthology.org/{anth_id}/", allow_404=True) or ""
    m = re.search(r'acl-abstract.*?<div class="?acl-markup-paragraphs"?>(.*?)</div>', page, flags=re.S)
    if not m:
        return ""
    text = re.sub(r"</p>\s*<p>", "\n\n", m.group(1))
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _semantic_scholar(ctx: Ctx, pub: Pub) -> dict:
    if pub.doi:
        pid = f"DOI:{pub.doi}"
    elif pub.arxiv:
        pid = f"ARXIV:{pub.arxiv}"
    elif pub.anthology:
        pid = f"ACL:{pub.anthology}"
    else:
        data = ctx.http.get("https://api.semanticscholar.org/graph/v1/paper/search/match",
                            params={"query": pub.title, "fields": "title,abstract,externalIds,openAccessPdf"},
                            headers=_s2_headers(), as_json=True, allow_404=True) or {}
        hit = (data.get("data") or [{}])[0]
        return hit if hit and titles_match(hit.get("title", ""), pub.title) else {}
    return ctx.http.get(f"https://api.semanticscholar.org/graph/v1/paper/{pid}",
                        params={"fields": "title,abstract,externalIds,openAccessPdf"},
                        headers=_s2_headers(), as_json=True, allow_404=True) or {}


def enrich(ctx: Ctx, pub: Pub, log: list[str]) -> None:
    def attempt(label, fn):
        try:
            fn()
        except (Blocked, Unavailable) as e:
            log.append(f"{label}: {e}")
        except Exception as e:  # enrichment is best effort
            log.append(f"{label}: {type(e).__name__}: {e}")

    # 1) official BibTeX
    def bib():
        if pub.bibtex or not pub.bib_url:
            return
        raw = ctx.http.get(pub.bib_url)
        entries = parse_bib(raw)
        if entries:
            b = pub_from_bib(entries[0], raw, "dblp")
            pub.bibtex = raw.strip()
            pub.container = pub.container or b.container
            pub.publisher = pub.publisher or b.publisher
            pub.doi = pub.doi or b.doi
    attempt("bibtex", bib)

    # 2) abstract: Anthology page -> arXiv -> Semantic Scholar
    if not pub.abstract and pub.anthology:
        attempt("anthology abstract", lambda: setattr(pub, "abstract", _anthology_abstract(ctx, pub.anthology)))

    def from_arxiv():
        a = arxiv_by_id(ctx, pub.arxiv) if pub.arxiv else arxiv_by_title(ctx, pub.title)
        if a and titles_match(a.title, pub.title):
            pub.arxiv = pub.arxiv or a.arxiv
            pub.abstract = pub.abstract or a.abstract
            pub.pdf = pub.pdf or a.pdf
    if not pub.abstract or not pub.arxiv:
        attempt("arxiv", from_arxiv)

    def from_s2():
        d = _semantic_scholar(ctx, pub)
        pub.abstract = pub.abstract or (d.get("abstract") or "")
        pub.arxiv = pub.arxiv or ((d.get("externalIds") or {}).get("ArXiv") or "")
        pub.pdf = pub.pdf or ((d.get("openAccessPdf") or {}).get("url") or "")
    if not pub.abstract:
        attempt("semantic scholar", from_s2)

    pub.abstract = re.sub(r"\s+", " ", pub.abstract or "").strip()
