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


S2_PAPER_FIELDS = "title,abstract,externalIds,openAccessPdf,tldr"


def _semantic_scholar(ctx: Ctx, pub: Pub) -> dict:
    """Look the paper up on Semantic Scholar by every id we know (S2 does not resolve all of them,
    e.g. some ACL Anthology ids are only found via their DOI), then by title."""
    ids = []
    if pub.doi:
        ids.append(f"DOI:{pub.doi}")
    if pub.anthology:
        ids += [f"ACL:{pub.anthology}", f"DOI:10.18653/v1/{pub.anthology}"]
    if pub.arxiv:
        ids.append(f"ARXIV:{pub.arxiv}")
    for pid in dict.fromkeys(ids):
        d = ctx.http.get(f"https://api.semanticscholar.org/graph/v1/paper/{pid}",
                         params={"fields": S2_PAPER_FIELDS}, headers=_s2_headers(),
                         as_json=True, allow_404=True)
        if d and d.get("paperId"):
            return d
    data = ctx.http.get("https://api.semanticscholar.org/graph/v1/paper/search/match",
                        params={"query": pub.title, "fields": S2_PAPER_FIELDS},
                        headers=_s2_headers(), as_json=True, allow_404=True) or {}
    hit = (data.get("data") or [{}])[0]
    return hit if hit and titles_match(hit.get("title", ""), pub.title) else {}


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

    # Semantic Scholar: TLDR (one-sentence summary used in news posts), plus abstract / PDF / arXiv
    # id if still missing. One lookup per new paper.
    def from_s2():
        d = _semantic_scholar(ctx, pub)
        pub.abstract = pub.abstract or (d.get("abstract") or "")
        pub.arxiv = pub.arxiv or ((d.get("externalIds") or {}).get("ArXiv") or "")
        pub.pdf = pub.pdf or ((d.get("openAccessPdf") or {}).get("url") or "")
        tldr = ((d.get("tldr") or {}).get("text") or "").strip()
        if tldr:
            pub.extra["tldr"] = tldr if tldr.endswith((".", "!", "?")) else tldr + "."
    if not pub.abstract or not pub.extra.get("tldr"):
        attempt("semantic scholar", from_s2)
    if pub.extra.get("tldr") and not pub.extra.get("tldr_source"):
        pub.extra["tldr_source"] = "semanticscholar"

    # no TLDR on Semantic Scholar: let Claude write the summary from the PDF (or the abstract)
    def from_claude():
        summarizer = ctx.summarizer
        if summarizer is None or not summarizer.enabled:
            return
        if not summarizer.available:
            ctx.summaries_missing += 1
            return
        pdf = pub.extra.get("_pdf") or (ctx.http.get_pdf(pub.pdf) if pub.pdf else None)
        text = summarizer.summarize(pub.title, pdf, pub.abstract)
        if text:
            pub.extra["tldr"] = text
            pub.extra["tldr_source"] = "claude (pdf)" if pdf else "claude (abstract)"
        else:
            ctx.summaries_missing += 1
    if not pub.extra.get("tldr"):
        attempt("claude summary", from_claude)

    if pub.arxiv and not pub.pdf:  # arXiv API may be unreachable, but the PDF URL is predictable
        pub.pdf = f"https://arxiv.org/pdf/{pub.arxiv}"
    pub.abstract = re.sub(r"\s+", " ", pub.abstract or "").strip()
