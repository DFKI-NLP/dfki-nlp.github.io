"""Reading and writing the Hugo site: content/publication/<folder>/ and content/post/<venue>/."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from .model import Pub, last_name, summary_sentence, make_bib, norm_title, parse_bib, slug, titles_match
from .settings import site as site_settings
from .venues import Venue

STOPWORDS = {"a", "an", "the", "on", "of", "in", "for", "to", "and", "with", "from", "by", "at", "is",
             "are", "do", "does", "how", "what", "when", "why", "which", "towards", "toward", "can",
             "we", "you", "it", "its", "beyond", "via", "using", "not"}

NUM_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
             "Eleven", "Twelve"]

BEGIN = "<!-- pubsync:begin (generated from the publication pages; text outside this block is kept) -->"
END = "<!-- pubsync:end -->"

PUB_TYPES = {"inproceedings": "paper-conference", "conference": "paper-conference",
             "article": "article-journal", "misc": "article", "phdthesis": "thesis",
             "mastersthesis": "thesis", "incollection": "chapter", "inbook": "chapter",
             "book": "book", "techreport": "report"}


def tidy_bib(raw: str) -> str:
    """Re-format single-line BibTeX (Crossref returns everything on one line); keep others verbatim."""
    if raw.strip().count("\n") >= 2:
        return raw
    try:
        import bibtexparser
        from bibtexparser.bwriter import BibTexWriter
        from bibtexparser.bparser import BibTexParser
        db = bibtexparser.loads(raw, parser=BibTexParser(common_strings=True))
        if db.entries:
            w = BibTexWriter()
            w.indent = "    "
            w.order_entries_by = None
            w.display_order = ["title", "author", "booktitle", "journal", "year", "month"]
            return w.write(db)
    except Exception:
        pass
    return raw


# --------------------------------------------------------------------------- front matter io

def read_front(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.S)
    if not m:
        return {}, text
    try:
        return yaml.safe_load(m.group(1)) or {}, m.group(2)
    except yaml.YAMLError:
        # fall back to a regex read of the title so dedup still works
        t = re.search(r"^title:\s*['\"]?(.*?)['\"]?\s*$", m.group(1), flags=re.M)
        return ({"title": t.group(1)} if t else {}), m.group(2)


class _Dumper(yaml.SafeDumper):
    pass


def _str_rep(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_rep)


def write_front(path: Path, fm: dict, body: str) -> None:
    head = yaml.dump(fm, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=10_000)
    path.write_text(f"---\n{head}---\n{body}", encoding="utf-8")


# --------------------------------------------------------------------------- existing publications

ID_PATTERNS = {
    "anthology": r"aclanthology\.org/(\d{4}\.[a-z0-9-]+\.\d+)",
    "arxiv": r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})",
    "openreview": r"openreview\.net/(?:forum|pdf)\?id=([\w-]+)",
    "doi": r"(?:doi\.org/|doi\s*[:=]\s*[{\"']?)(10\.\d{4,9}/[^\s\"'}]+)",
}


@dataclass
class ExistingPub:
    folder: str
    title: str
    ids: dict = field(default_factory=dict)
    status: str = ""          # "", "preliminary", "published" (pubsync-managed pages only)
    authors: list = field(default_factory=list)
    year: int | None = None

    def matches(self, pub: Pub) -> bool:
        for k in ("doi", "arxiv", "anthology", "openreview"):
            mine, theirs = self.ids.get(k), getattr(pub, k)
            if mine and theirs and mine.lower().rstrip("/.") == theirs.lower().rstrip("/."):
                return True
        return titles_match(self.title, pub.title)


def paper_summary(fm: dict) -> str:
    """One-sentence summary for news posts: Semantic Scholar's TLDR if we have one, otherwise the
    contribution sentence of the abstract."""
    tldr = str((fm.get("pubsync") or {}).get("tldr") or "").strip()
    return tldr or summary_sentence(str(fm.get("abstract") or ""))


_COUNT = re.compile(r"\b(\d+|" + "|".join(NUM_WORDS[1:]) + r")(\s+)(papers?)\b", flags=re.I)


def bump_count(title: str, added: int) -> str | None:
    """'Two papers by … accepted to X' -> 'Three papers by …'; None if the title has no paper count."""
    m = _COUNT.search(title)
    if not m:
        return None
    word = m.group(1)
    if word.isdigit():
        n = int(word) + added
        new = str(n)
    else:
        n = [w.lower() for w in NUM_WORDS].index(word.lower()) + added
        new = NUM_WORDS[n] if n < len(NUM_WORDS) else str(n)
        if word.islower():
            new = new.lower()
    noun = "paper" if n == 1 else "papers"
    return title[:m.start()] + f"{new}{m.group(2)}{noun}" + title[m.end():]


class Site:
    def __init__(self, root: Path, dry_run: bool = False):
        self.root = root
        self.pub_dir = root / "content" / "publication"
        self.post_dir = root / "content" / "post"
        self.dry_run = dry_run
        self.pubs: list[ExistingPub] = []
        self._load()

    def _load(self) -> None:
        for d in sorted(self.pub_dir.iterdir()):
            idx = d / "index.md"
            if not idx.exists():
                continue
            fm, _ = read_front(idx)
            blob = idx.read_text(encoding="utf-8")
            bib = d / "cite.bib"
            title = str(fm.get("title") or "")
            if bib.exists():
                btxt = bib.read_text(encoding="utf-8", errors="replace")
                blob += "\n" + btxt
                if not title:
                    try:
                        title = (parse_bib(btxt) or [{}])[0].get("title", "")
                    except Exception:
                        pass
            ids = {}
            for k, pat in ID_PATTERNS.items():
                m = re.search(pat, blob, flags=re.I)
                if m:
                    ids[k] = m.group(1).rstrip(".,)/")
            if fm.get("doi"):
                ids["doi"] = str(fm["doi"]).strip()
            ps = fm.get("pubsync") or {}
            dt = str(fm.get("date") or "")
            self.pubs.append(ExistingPub(folder=d.name, title=title, ids=ids, status=ps.get("status", ""),
                                         authors=list(fm.get("authors") or []),
                                         year=int(dt[:4]) if dt[:4].isdigit() else None))

    def find(self, pub: Pub) -> ExistingPub | None:
        return next((e for e in self.pubs if e.matches(pub)), None)

    def known_names(self, since: int) -> set[str]:
        """Names of everyone who co-authored a group publication recently (for confirming name hits)."""
        from .model import name_key
        return {name_key(a) for e in self.pubs if (e.year or 0) >= since for a in e.authors if a}

    # ----------------------------------------------------------------------- writing publications

    def folder_name(self, pub: Pub, venue: Venue | None) -> str:
        first = slug(last_name(pub.authors[0])) if pub.authors else "anon"
        if site_settings()["folder_style"] == "acl":
            # ACL Anthology bibkey style: hennig-2025-title, hennig-binder-2025-title, hennig-etal-2025-title
            if len(pub.authors) == 2:
                first += "-" + slug(last_name(pub.authors[1]))
            elif len(pub.authors) > 2:
                first += "-etal"
            v = str(pub.year or (venue.year if venue else "") or "")
        else:
            v = f"{venue.key}{venue.year}" if venue else f"pub{pub.year or ''}"
        words = [w for w in slug(pub.title).split("-") if w]
        taken = {e.folder for e in self.pubs} | {p.name for p in self.pub_dir.iterdir()}
        n = 1
        # first title word(s); skip leading words that carry no meaning
        while n < len(words) and all(w in STOPWORDS or len(w) < 3 for w in words[:n]):
            n += 1
        if site_settings()["folder_style"] == "acl" and n > 1:
            words, n = words[n - 1:], 1     # ACL keys: the first meaningful word only ("…-2025-effect")
        while True:
            name = f"{first}-{v}-{'-'.join(words[:n])}".strip("-")
            if name not in taken:
                return name
            if n < min(len(words), 6):
                n += 1
            else:
                i = 2
                while f"{name}-{i}" in taken:
                    i += 1
                return f"{name}-{i}"

    def front_for(self, pub: Pub, venue: Venue | None) -> dict:
        x = pub.extra
        ptype = x.get("type") or PUB_TYPES.get(pub.entry_type, "paper-conference")
        if pub.preliminary and venue and venue.key == "arxiv":
            ptype = "article"
        short = x.get("publication_short") or ""
        if not short and venue:
            short = "arXiv" if venue.key == "arxiv" else (f"Findings of {venue.label}" if venue.findings else venue.label)
        publication = x.get("publication") or pub.container or (f"{venue.name} ({venue.label})" if venue and venue.name else short)
        links = []
        if pub.anthology:
            links.append({"name": "ACL Anthology", "url": f"https://aclanthology.org/{pub.anthology}/"})
        if pub.openreview:
            links.append({"name": "OpenReview", "url": f"https://openreview.net/forum?id={pub.openreview}"})
        if pub.arxiv:
            links.append({"name": "arXiv", "url": f"https://arxiv.org/abs/{pub.arxiv}"})
        if pub.url and not any(l["url"].rstrip("/") == pub.url.rstrip("/") for l in links) \
                and "doi.org" not in pub.url and "scholar.google" not in pub.url:
            links.append({"name": "URL", "url": pub.url})
        now = datetime.now(timezone.utc).replace(microsecond=0)
        fm = {
            "title": pub.title,
            "authors": pub.authors,
            "date": x.get("date") or pub.date or now.date().isoformat(),
            "publishDate": now.isoformat().replace("+00:00", "Z"),
            "publication_types": [ptype],
            "publication": publication,
            "publication_short": short,
            "abstract": pub.abstract,
            "summary": "",
            "tags": list(x.get("tags") or []),
            "featured": False,
            "doi": "" if (pub.doi or "").lower().startswith("10.48550/") else pub.doi,
            "url_pdf": x.get("url_pdf") or pub.pdf,
            "url_code": x.get("url_code", ""),
            "url_dataset": x.get("url_dataset", ""),
            "url_slides": x.get("url_slides", ""),
            "url_poster": x.get("url_poster", ""),
            "url_video": x.get("url_video", ""),
            "links": links,
            "projects": list(x.get("projects") or []),
            "image": {"caption": "", "focal_point": "", "preview_only": False},
            "pubsync": {
                "status": "preliminary" if pub.preliminary else "published",
                "venue": venue.id if venue else "",
                "sources": pub.sources,
                "added": date.today().isoformat(),
                **({"tldr": pub.extra["tldr"], "tldr_source": pub.extra.get("tldr_source", "")}
                   if pub.extra.get("tldr") else {}),
            },
        }
        return fm

    def write_pub(self, pub: Pub, venue: Venue | None) -> str:
        folder = self.folder_name(pub, venue)
        fm = self.front_for(pub, venue)
        bib = tidy_bib(pub.bibtex) if pub.bibtex else make_bib(pub)
        if not self.dry_run:
            d = self.pub_dir / folder
            d.mkdir(parents=True)
            write_front(d / "index.md", fm, "")
            (d / "cite.bib").write_text(bib.rstrip() + "\n", encoding="utf-8")
        self.pubs.append(ExistingPub(folder=folder, title=pub.title, status=fm["pubsync"]["status"],
                                     authors=pub.authors, year=pub.year,
                                     ids={k: getattr(pub, k) for k in ("doi", "arxiv", "anthology", "openreview") if getattr(pub, k)}))
        return folder

    def upgrade_pub(self, existing: ExistingPub, pub: Pub, venue: Venue | None) -> None:
        """A preliminary (manual / preprint) page now has an official record: refresh it in place,
        keeping anything a human filled in (abstract, code links, projects, tags, ...)."""
        d = self.pub_dir / existing.folder
        old, body = read_front(d / "index.md")
        new = self.front_for(pub, venue)
        merged = dict(old)
        for k in ("title", "authors", "date", "publication_types", "publication", "publication_short", "doi"):
            if new.get(k):
                merged[k] = new[k]
        for k in ("abstract", "url_pdf", "url_code", "url_dataset"):
            if not old.get(k) and new.get(k):
                merged[k] = new[k]
        links = list(old.get("links") or [])
        for l in new["links"]:
            if not any((o or {}).get("url") == l["url"] for o in links):
                links.append(l)
        merged["links"] = links
        merged["pubsync"] = {**(old.get("pubsync") or {}), **new["pubsync"],
                             "added": (old.get("pubsync") or {}).get("added", new["pubsync"]["added"]),
                             "upgraded": date.today().isoformat()}
        existing.status = merged["pubsync"]["status"]
        if not self.dry_run:
            write_front(d / "index.md", merged, body)
            (d / "cite.bib").write_text((tidy_bib(pub.bibtex) if pub.bibtex else make_bib(pub)).rstrip() + "\n", encoding="utf-8")

    # ----------------------------------------------------------------------- news posts

    def find_post(self, venue: Venue, aliases: list[str]) -> Path | None:
        names = [f"{venue.key}{venue.year}", f"{venue.key}-{venue.year}", f"{venue.key}_{venue.year}"]
        names += [a.format(year=venue.year) for a in aliases]
        for n in names:
            p = self.post_dir / n / "index.md"
            if p.exists():
                return p
        for p in self.post_dir.glob("*/index.md"):
            fm, _ = read_front(p)
            if fm.get("pubsync_venue") == venue.id:
                return p
        return None

    # ----------------------------------------------------------------------- post text (local runs)

    def post_info(self, path: Path) -> dict:
        """Everything needed to write a post's text: venue, title, and the cited papers."""
        fm, body = read_front(path)
        papers = []
        for folder in dict.fromkeys(re.findall(r'cite page="/publication/([^"]+)"', body)):
            p = self.pub_dir / folder / "index.md"
            if not p.exists():
                papers.append({"folder": folder, "missing": True})
                continue
            pfm, _ = read_front(p)
            ps = pfm.get("pubsync") or {}
            papers.append({
                "folder": folder,
                "title": pfm.get("title", ""),
                "authors": list(pfm.get("authors") or []),
                "venue": str(pfm.get("publication_short") or "").strip("* "),
                "publication": str(pfm.get("publication") or "").strip("* "),
                "summary": ps.get("tldr", ""),
                "abstract": str(pfm.get("abstract") or ""),
                "pdf": pfm.get("url_pdf") or "",
            })
        text = body
        if BEGIN in text and END in text:
            text = text.replace(BEGIN, "").replace(END, "")
        cites = list(re.finditer(r"^\{\{<\s*cite .*$", text, flags=re.M))
        prose = (text[:cites[0].start()] if cites else text).strip()
        after = text[cites[-1].end():].strip() if cites else ""
        return {"post": path.parent.name, "title": fm.get("title", ""), "date": str(fm.get("date", "")),
                "venue": fm.get("pubsync_venue", ""), "current_text": prose,
                "kept_after_citations": after, "papers": papers}

    def set_post_text(self, path: Path, text: str, title: str | None = None) -> None:
        """Replace the post's prose with `text`; keep front matter, the citation list and anything
        after it (e.g. an "Additional papers" list). The post becomes hand-written: no pubsync block."""
        raw = path.read_text(encoding="utf-8")
        m = re.match(r"^(---\s*\n.*?\n---\s*\n?)(.*)$", raw, flags=re.S)
        front, body = (m.group(1), m.group(2)) if m else ("", raw)
        body = body.replace(BEGIN + "\n", "").replace(BEGIN, "").replace(END + "\n", "").replace(END, "")
        cites = list(re.finditer(r"^\{\{<\s*cite .*$", body, flags=re.M))
        cite_lines = "\n".join(c.group(0) for c in cites)
        tail = body[cites[-1].end():].strip("\n") if cites else ""
        new_body = "\n" + text.strip() + "\n\n" + cite_lines + "\n" + (f"\n{tail}\n" if tail else "")
        if title:
            front = re.sub(r"^title:.*$", lambda _: "title: " + json.dumps(title, ensure_ascii=False),
                           front, count=1, flags=re.M)
        front = re.sub(r"^lastmod:.*$", f"lastmod: {date.today().isoformat()}", front, count=1, flags=re.M)
        if not self.dry_run:
            path.write_text(front + new_body, encoding="utf-8")

    def set_projects(self, path: Path, projects: list[str]) -> bool:
        """Set the `projects` front matter field in place (other lines, comments and order untouched).
        Returns True if the file changed."""
        raw = path.read_text(encoding="utf-8")
        m = re.match(r"^(---\s*\n)(.*?\n)(---\s*\n?.*)$", raw, flags=re.S)
        if not m:
            return False
        head, front, rest = m.groups()
        line = "projects: " + ("[" + ", ".join(json.dumps(p, ensure_ascii=False) if not re.fullmatch(r"[\w.-]+", p)
                                                  else p for p in projects) + "]")
        block = re.compile(r"^projects:[ \t]*(?:\[[^\n]*\])?[ \t]*(?:#[^\n]*)?\n(?:[ \t]*-[^\n]*\n)*", flags=re.M)
        if block.search(front):
            new_front = block.sub(lambda _: line + "\n", front, count=1)
        else:
            new_front = front + line + "\n"
        if new_front == front:
            return False
        if not self.dry_run:
            path.write_text(head + new_front + rest, encoding="utf-8")
        return True

    def posts_citing(self, folder: str) -> list[Path]:
        pat = f'page="/publication/{folder}"'
        return [p for p in self.post_dir.glob("*/index.md") if pat in p.read_text(encoding="utf-8")]

    def _pub_summary(self, folder: str) -> tuple[str, bool]:
        p = self.pub_dir / folder / "index.md"
        if not p.exists():  # dry run
            return f"- {folder}", False
        fm, _ = read_front(p)
        authors = list(fm.get("authors") or [])
        who = f"{last_name(authors[0])} et al." if len(authors) > 2 else " and ".join(last_name(a) for a in authors)
        line = f'- **{fm.get("title", "")}** ({who})'
        summary = paper_summary(fm)
        if summary:
            line += f": {summary}"
        return line, "findings" in str(fm.get("publication_short", "")).lower()

    def _added_paragraph(self, folder: str, post_venue: Venue, first: bool) -> str:
        """'In addition, the paper "X" by Y et al. has been accepted to …. The paper proposes …'"""
        p = self.pub_dir / folder / "index.md"
        fm = read_front(p)[0] if p.exists() else {"title": folder}
        authors = list(fm.get("authors") or [])
        who = (f"{last_name(authors[0])} et al." if len(authors) > 2
               else " and ".join(last_name(a) for a in authors)) or "group members"
        short = str(fm.get("publication_short") or "").strip("* ")
        where = ""
        if short and short.lower() not in (post_venue.label.lower(), f"findings of {post_venue.label}".lower()):
            # e.g. a co-located workshop: name it
            full = re.sub(r"^\*?(Proceedings of (the )?)", "", str(fm.get("publication") or "")).strip("* ")
            acr = short.rsplit(" ", 1)[0].lower()
            # "… Processing (GeBNLP)" + "(GeBNLP 2025)": drop the name's own trailing acronym
            full = re.sub(r"\s*\(([^()]*)\)\s*$",
                          lambda m: "" if acr and acr in m.group(1).lower() else m.group(0), full)
            where = f" to the {full} ({short})" if full and full != short else f" to {short}"
        elif short.lower().startswith("findings"):
            where = " to the Findings"
        lead = "In addition, the paper" if first else "The paper"
        also = "" if first else " also"
        text = f'{lead} "{fm.get("title", folder)}" by {who} has{also} been accepted{where}.'
        summary = paper_summary(fm)
        if summary:
            text += " " + summary
        return text

    def _render_block(self, venue: Venue, folders: list[str]) -> tuple[str, str]:
        n = len(folders)
        nw = NUM_WORDS[n] if n < len(NUM_WORDS) else str(n)
        summaries = [self._pub_summary(f) for f in folders]
        n_find = sum(1 for _, f in summaries if f)
        where = f"the [{venue.name} ({venue.label})]({venue.url})" if venue.name and venue.url else \
            (f"the {venue.name} ({venue.label})" if venue.name else venue.label)
        intro = (f"{nw} paper{'s' if n != 1 else ''} from {site_settings()['researchers']} "
                 f"{'have' if n != 1 else 'has'} been accepted to {where}")
        if n_find:
            intro += f" ({'all' if n_find == n else n_find} as Findings paper{'s' if n_find != 1 else ''})"
        intro += "."
        cites = "\n".join(f'{{{{< cite page="/publication/{f}" view="4" >}}}}' for f in folders)
        block = f"{BEGIN}\n{intro}\n\n" + "\n".join(s for s, _ in summaries) + f"\n\n{cites}\n{END}\n"
        title = f"{nw} paper{'s' if n != 1 else ''} by {site_settings()['name']} authors accepted to {venue.label}"
        return block, title

    def _projects(self, folders: list[str]) -> list[str]:
        out: list[str] = []
        for f in folders:
            p = self.pub_dir / f / "index.md"
            if p.exists():
                out += [x for x in (read_front(p)[0].get("projects") or []) if x not in out]
        return out

    def create_post(self, venue: Venue, folders: list[str], month: int | None = None) -> Path:
        """New news post, dated to the conference: YYYY-MM-01 if the papers' metadata has a month,
        else YYYY-01-01 (today if the venue year is unknown)."""
        d = self.post_dir / venue.id
        block, title = self._render_block(venue, folders)
        today = date.today()
        when = date(venue.year, month or 1, 1) if venue.year else today
        fm = {"title": title, "subtitle": "", "summary": "", "authors": [], "tags": [], "categories": [],
              "date": when.isoformat()}
        if when > today:  # Hugo hides future-dated pages; publish now, sort by conference date
            fm["publishDate"] = today.isoformat()
        fm.update({"lastmod": today.isoformat(), "featured": False, "draft": False,
              "image": {"caption": "", "focal_point": "", "preview_only": False},
              "projects": self._projects(folders), "pubsync_venue": venue.id})
        if not self.dry_run:
            d.mkdir(parents=True, exist_ok=True)
            write_front(d / "index.md", fm, "\n" + block)
        return d / "index.md"

    def add_to_post(self, path: Path, venue: Venue, folders: list[str]) -> list[str]:
        """Add papers to an existing post. Returns notes for the report (empty for generated posts,
        whose managed block is simply regenerated)."""
        # Edit the raw text so hand-written front matter (comments, ordering) survives untouched.
        raw = path.read_text(encoding="utf-8")
        m = re.match(r"^(---\s*\n.*?\n---\s*\n?)(.*)$", raw, flags=re.S)
        front, body = (m.group(1), m.group(2)) if m else ("", raw)
        fm, _ = read_front(path)
        cited = re.findall(r'cite page="/publication/([^"]+)"', body)
        new = [f for f in folders if f not in cited]
        notes: list[str] = []
        if not new:
            return notes
        if BEGIN in body and END in body:
            pre, rest = body.split(BEGIN, 1)
            block_old, post = rest.split(END, 1)
            in_block = re.findall(r'cite page="/publication/([^"]+)"', block_old)
            block, title = self._render_block(venue, in_block + new)
            body = pre + block.rstrip("\n") + post
            if fm.get("pubsync_venue"):
                front = re.sub(r"^title:.*$", lambda _: "title: " + json.dumps(title, ensure_ascii=False),
                               front, count=1, flags=re.M)
            regenerated = True
        else:
            # hand-written post: keep its prose, add a short paragraph per new paper before the
            # citation list, append the cite lines and bump the paper count in the title
            paras = "\n\n".join(self._added_paragraph(f, venue, i == 0) for i, f in enumerate(new))
            lines = "\n".join(f'{{{{< cite page="/publication/{f}" view="4" >}}}}' for f in new)
            cites = list(re.finditer(r"^\{\{<\s*cite .*$", body, flags=re.M))
            if cites:
                i = cites[-1].end()
                body = body[:i] + "\n" + lines + body[i:]
                j = cites[0].start()
                body = body[:j].rstrip("\n") + "\n\n" + paras + "\n\n" + body[j:]
            else:
                body = body.rstrip("\n") + "\n\n" + paras + "\n\n" + lines + "\n"
            tline = re.search(r"^title:(.*)$", front, flags=re.M)
            new_title = bump_count(tline.group(1), len(new)) if tline else None
            if new_title is not None:
                front = front[:tline.start(1)] + new_title + front[tline.end(1):]
                notes.append(f"title → `{new_title.strip().strip(chr(34) + chr(39))}`")
            else:
                notes.append("no paper count in the title, title unchanged")
            notes.append("summary paragraph added; check that the intro text still fits")
            regenerated = False
        front = re.sub(r"^lastmod:.*$", f"lastmod: {date.today().isoformat()}", front, count=1, flags=re.M)
        if not self.dry_run:
            path.write_text(front + body, encoding="utf-8")
        return notes
