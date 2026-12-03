"""The sync run: collect -> group/merge -> dedupe against the site -> enrich -> write pages -> news posts."""
from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from typing import Callable
from pathlib import Path

import yaml

from .enrich import enrich
from .llm import Summarizer
from .projects import ProjectMatcher, pdf_url
from .net import Blocked, Http, Unavailable
from .model import Pub, cid, full_name_key, name_key, norm_title, titles_match
from .settings import site as site_settings
from .site import Site
from .sources import NAME_SEARCH_SOURCES, SOURCES, Ctx, profile_id
from .venues import Venue, VenueResolver

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).resolve().parent / "config"
SOURCE_ORDER = ["manual"] + list(SOURCES)


def load_yaml(name: str) -> dict:
    p = CONFIG / name
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


@dataclass
class Report:
    new: list[str] = field(default_factory=list)
    upgraded: list[str] = field(default_factory=list)
    posts_created: list[str] = field(default_factory=list)
    posts_updated: list[str] = field(default_factory=list)
    attention: list[str] = field(default_factory=list)
    source_errors: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    # candidates mode (nothing written): what an import would do
    candidates: list[Pub] = field(default_factory=list)
    scholar_only: list[Pub] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)

    def markdown(self, dry_run: bool) -> str:
        out = ["## Publication sync report" + (" (dry run, nothing written)" if dry_run else ""), ""]
        if self.stats:
            out.append("Records fetched per source: " + ", ".join(f"{k}: {v}" for k, v in self.stats.items()))
            out.append("")
        for title, items in (("New publications", self.new), ("Upgraded preliminary publications", self.upgraded),
                             ("News posts created", self.posts_created), ("News posts updated", self.posts_updated),
                             ("Added to ignore.yaml", self.ignored),
                             ("Needs attention", self.attention), ("Source problems", self.source_errors)):
            out.append(f"### {title}")
            out += [f"- {i}" for i in items] or ["- none"]
            out.append("")
        return "\n".join(out)


def manual_pubs() -> list[Pub]:
    out = []
    for e in load_yaml("manual.yaml").get("publications") or []:
        if not e or not e.get("title"):
            continue
        d = str(e.get("date") or "")
        pub = Pub(title=str(e["title"]).strip(), authors=[str(a).strip() for a in e.get("authors") or []],
                  year=int(d[:4]) if d[:4].isdigit() else None,
                  month=int(d[5:7]) if d[5:7].isdigit() else None,
                  day=int(d[8:10]) if d[8:10].isdigit() else None,
                  entry_type={"paper-conference": "inproceedings", "article-journal": "article",
                              "article": "misc", "thesis": "phdthesis"}.get(e.get("type", ""), "inproceedings"),
                  container=str(e.get("publication") or ""),
                  abstract=str(e.get("abstract") or "").strip(),
                  doi=str(e.get("doi") or ""), arxiv=str(e.get("arxiv") or ""),
                  openreview=str(e.get("openreview") or ""),
                  url=str(e.get("url") or ""), pdf=str(e.get("pdf") or ""),
                  venue_hint=str(e.get("venue") or ""),
                  preliminary=e.get("status", "preliminary") != "published",
                  sources=["manual"])
        m = re.search(r"openreview\.net/(?:forum|pdf)\?id=([\w-]+)", pub.url)
        if m and not pub.openreview:
            pub.openreview = m.group(1)
        m = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", pub.url)
        if m and not pub.arxiv:
            pub.arxiv = m.group(1)
        if pub.openreview and not pub.url:
            pub.url = f"https://openreview.net/forum?id={pub.openreview}"
        for k_src, k_dst in (("venue", "venue"), ("publication", "publication"), ("type", "type"),
                             ("publication_short", "publication_short"), ("projects", "projects"),
                             ("tags", "tags"), ("code", "url_code"), ("dataset", "url_dataset"),
                             ("slides", "url_slides"), ("poster", "url_poster"), ("video", "url_video"),
                             ("news", "news")):
            if e.get(k_src) not in (None, "", []):
                pub.extra[k_dst] = e[k_src]
        if e.get("date"):
            pub.extra["date"] = d
        out.append(pub)
    return out


def _is_ignored(pub: Pub, ignore: list) -> bool:
    keys = {norm_title(str(i)) for i in ignore} | {str(i).lower() for i in ignore}
    return bool({norm_title(pub.title), pub.doi.lower(), pub.arxiv.lower(), pub.anthology.lower(),
                 pub.openreview.lower()} & (keys - {""}))


def add_to_ignore(pub: Pub, note: str) -> None:
    """Append the title to ignore.yaml (as text, so the comments in the file survive)."""
    path = CONFIG / "ignore.yaml"
    text = path.read_text(encoding="utf-8") if path.exists() else "ignore:\n"
    text = re.sub(r"^ignore:\s*\[\]\s*$", "ignore:", text, flags=re.M)
    title = json.dumps(pub.title, ensure_ascii=False)
    text = text.rstrip("\n") + f"\n  - {title}  # {note}\n"
    path.write_text(text, encoding="utf-8")


def run(*, sources: list[str] | None = None, authors: list[str] | None = None, since: int | None = None,
        dry_run: bool = False, do_enrich: bool = True, log=print,
        collect_only: bool = False, approve: Callable[[str, Pub], str] | None = None,
        summaries: dict[str, str] | None = None,
        projects: dict[str, list[str]] | None = None) -> Report:
    """collect_only: only fill rep.candidates / scholar_only / pending, write nothing.
    approve(kind, pub) -> "yes" | "no" | "ignore" decides about automatically found papers
    (kind "new") and Scholar-only listings (kind "scholar"); manual entries need no approval.
    summaries: {paper title: one-sentence summary} written by hand (or by Claude Code in a local run);
    they take priority over Semantic Scholar TLDRs and Claude API summaries.
    projects: {paper id (model.cid): [project folders]} confirmed by the user (candidates issue,
    --confirm); papers without an entry get the projects suggested from their acknowledgments."""
    if collect_only:
        dry_run, do_enrich = True, False
    cfg = load_yaml("authors.yaml")
    venues_cfg = load_yaml("venues.yaml")
    ignore = load_yaml("ignore.yaml").get("ignore") or []
    since = since or int(cfg.get("since", 2025))
    people: dict = cfg.get("authors") or {}
    if authors:
        people = {k: v for k, v in people.items() if k in authors}
    use = [s for s in SOURCE_ORDER if (not sources or s in sources) and s not in (cfg.get("disabled_sources") or [])]

    rep = Report()
    ctx = Ctx(Http(), since)
    ctx.summarizer = Summarizer(enabled=cfg.get("claude_summaries", True))
    site = Site(ROOT, dry_run=dry_run)
    resolver = VenueResolver(venues_cfg)
    matcher = ProjectMatcher(load_yaml("projects.yaml"), ROOT / "content" / "project")
    unknown_funding: dict[str, list[str]] = {}   # funding name/grant -> paper titles

    # ---------------------------------------------------------------- collect
    found: list[Pub] = []
    if "manual" in use:
        found += manual_pubs()
        rep.stats["manual"] = len(found)
    for src in use:
        if src == "manual":
            continue
        n = 0
        for slug, a in people.items():
            ident = (a or {}).get(src)
            if not ident:
                continue
            log(f"[{src}] {slug} ({ident})")
            try:
                pubs = SOURCES[src](ctx, slug, a, profile_id(src, ident))
            except Blocked as e:
                rep.source_errors.append(f"**{src}** blocked: {e}; skipped for all authors")
                break
            except Unavailable as e:
                rep.source_errors.append(f"**{src}**: {e}")
                break
            except Exception as e:
                rep.source_errors.append(f"**{src}** / {slug}: {type(e).__name__}: {e}")
                continue
            me = name_key(a.get("name", slug.replace("-", " ")))
            aliases = {name_key(x) for x in a.get("aliases") or []} | {me}
            for p in pubs:
                if src in NAME_SEARCH_SOURCES and p.authors and not ({name_key(x) for x in p.authors} & aliases):
                    continue
                p.found_for.add(slug)
                found.append(p)
                n += 1
        rep.stats[src] = n

    # ---------------------------------------------------------------- group & merge
    found = [p for p in found if p.title and (p.year or since) >= since and not _is_ignored(p, ignore)]
    groups: list[list[Pub]] = []
    for p in found:
        g = next((g for g in groups if any(p.same_as(q) for q in g)), None)
        (g.append(p) if g is not None else groups.append([p]))
    merged = []
    for g in groups:
        g.sort(key=lambda p: (p.detect_only, p.preliminary, SOURCE_ORDER.index(p.sources[0])))
        # a manual entry contributes its overrides, but official data wins when present
        official = [p for p in g if not p.detect_only and not (p.preliminary and "manual" in p.sources)]
        base = official[0] if official else g[0]
        for q in g:
            if q is not base:
                base.merge(q)
        merged.append(base)

    # ---------------------------------------------------------------- dedupe, write
    known = site.known_names(since - 3) | {name_key(a.get("name", "")) for a in (cfg.get("authors") or {}).values()}
    # every tracked author (not only the --authors subset), incl. aliases
    # strict_name: true -> only the full first name counts ("P. Thomas" is not enough)
    tracked, tracked_strict = set(), set()
    for slug, a in (cfg.get("authors") or {}).items():
        a = a or {}
        names = [a.get("name") or slug.replace("-", " ")] + list(a.get("aliases") or [])
        if a.get("strict_name"):
            tracked_strict |= {full_name_key(x) for x in names}
        else:
            tracked |= {name_key(x) for x in names}
    tracked.discard("")
    tracked_strict.discard("")

    def has_tracked_author(p: Pub) -> bool:
        return bool({name_key(x) for x in p.authors} & tracked or {full_name_key(x) for x in p.authors} & tracked_strict)

    required = set(site_settings()["require_projects"])

    def not_funded(p: Pub) -> bool | None:
        """True: the acknowledgments don't name a required project; None: no PDF to check; False: fine."""
        if not required:
            return False
        sug = p.extra.get("_suggestion")
        if sug is None or not sug.has_pdf:
            return None
        return not (set(sug.projects) & required)

    news: "OrderedDict[str, tuple[Venue, list[str], list[int]]]" = OrderedDict()  # venue, folders, months
    for pub in merged:
        existing = site.find(pub)
        label = f"\"{pub.title}\" ({pub.year or '?'}; via {', '.join(pub.sources)})"
        if not pub.detect_only and not has_tracked_author(pub):
            # e.g. a namesake's paper on a shared Anthology page, or a wrong ORCID iD
            if not existing:
                msg = f"{label} — authors: {', '.join(pub.authors[:6]) or '?'}"
                rep.rejected.append(msg)
                rep.attention.append(f"No tracked author in the author list (not imported): {msg}")
            continue
        if existing:
            if existing.status == "preliminary" and not pub.preliminary and not pub.detect_only:
                if collect_only:
                    rep.pending.append(f"Upgrade `{existing.folder}` with the official record ({', '.join(pub.sources)})")
                    continue
                _apply_summary(pub, summaries, rep)
                if do_enrich:
                    enrich(ctx, pub, [])
                venue = resolver.resolve(pub)
                site.upgrade_pub(existing, pub, venue)
                rep.upgraded.append(f"`{existing.folder}` ← {label}")
                _queue_news(news, venue, existing.folder, pub, site, resolver)
            continue
        if pub.detect_only:
            if collect_only:
                rep.scholar_only.append(pub)
                continue
            if approve and approve("scholar", pub) == "ignore":
                if not dry_run:
                    add_to_ignore(pub, f"listed only on {', '.join(pub.sources)}; ignored {date.today()}")
                rep.ignored.append(label)
                continue
            rep.attention.append(f"Only listed on {', '.join(pub.sources)} (no usable metadata, not imported): {label}"
                                 " — add it to `manual.yaml` or `ignore.yaml`")
            continue
        if set(pub.sources) <= NAME_SEARCH_SOURCES:
            others = {name_key(x) for x in pub.authors} - {name_key((people.get(s) or {}).get("name", "")) for s in pub.found_for}
            if not others & known:
                rep.attention.append(f"Name match on arXiv without a known co-author (not imported): {label}"
                                     f" https://arxiv.org/abs/{pub.arxiv}")
                continue
        if pub.preliminary and "manual" not in pub.sources and not cfg.get("import_preprints", True):
            continue
        if collect_only:
            if "manual" in pub.sources:
                rep.pending.append(f"Add manual entry \"{pub.title}\"")
            else:
                pub.extra.setdefault("_venue", resolver.resolve(pub))
                suggest_projects(ctx, matcher, pub, log)
                pub.extra["_unfunded"] = not_funded(pub)
                rep.candidates.append(pub)
            continue
        if approve and "manual" not in pub.sources:
            suggest_projects(ctx, matcher, pub, log)
            decision = approve("new", pub)
            if decision == "ignore":
                if not dry_run:
                    add_to_ignore(pub, f"rejected {date.today()}")
                rep.ignored.append(label)
                continue
            if decision != "yes":
                continue
        elif required and "manual" not in pub.sources:
            # no one confirmed this paper: import it only if its acknowledgments name a required project
            suggest_projects(ctx, matcher, pub, log)
            if not_funded(pub) is not False:
                why = "no PDF to check the acknowledgments" if not_funded(pub) is None else \
                    f"acknowledgments don't name {' / '.join(required)}"
                rep.attention.append(f"Not imported ({why}): {label}")
                continue
        _decide_projects(ctx, matcher, pub, projects, rep, log)
        for u in (pub.extra.get("_suggestion").unknown if pub.extra.get("_suggestion") else []):
            unknown_funding.setdefault(u, []).append(pub.title)
        enrich_log: list[str] = []
        _apply_summary(pub, summaries, rep)
        if do_enrich:
            enrich(ctx, pub, enrich_log)
        venue = resolver.resolve(pub)
        if cfg.get("workshops_in_main_post"):
            _colocated(ctx, pub, venue, venues_cfg)
        folder = site.write_pub(pub, venue)
        notes = []
        if not pub.abstract:
            notes.append("no abstract found")
        if not venue:
            notes.append("venue unknown")
        if not pub.pdf:
            notes.append("no PDF link")
        ptxt = ", ".join(pub.extra.get("projects") or []) or "none"
        rep.new.append(f"`{folder}` — {label}; venue: {venue.label if venue else '?'}; projects: {ptxt}"
                       + (f" — ⚠ {', '.join(notes)}" if notes else ""))
        if notes:
            rep.attention.append(f"`{folder}`: {', '.join(notes)}")
        _queue_news(news, venue, folder, pub, site, resolver)

    if unknown_funding:
        rep.attention.append("Acknowledgments name funding without a project page or entry in "
                             "`config/projects.yaml`: " + "; ".join(
                                 f"{u} ({len(t)} paper{'s' if len(t) > 1 else ''})" for u, t in unknown_funding.items()))
    if ctx.summaries_missing:
        why = ctx.summarizer.disabled_reason or "Claude gave no usable answer"
        rep.attention.append(f"{ctx.summaries_missing} paper(s) without a TLDR got the abstract-based summary "
                             f"sentence instead of a Claude summary ({why}); check them in the news post")

    # ---------------------------------------------------------------- news posts
    for vid, (venue, folders, months) in news.items():
        aliases = (venues_cfg.get(venue.key) or {}).get("post_aliases", [])
        post = site.find_post(venue, aliases)
        if post is None:
            month = max(set(months), key=months.count) if months else None
            path = site.create_post(venue, folders, month=month)
            rep.posts_created.append(f"`{path.parent.name}` with {len(folders)} publication(s)")
        else:
            notes = site.add_to_post(post, venue, folders)
            rep.posts_updated.append(f"`{post.parent.name}`: added {', '.join(f'`{f}`' for f in folders)}"
                                     + (f" — {'; '.join(notes)}" if notes else ""))
    return rep


def suggest_projects(ctx: Ctx, matcher: ProjectMatcher, pub: Pub, log=print) -> None:
    """Download the paper's PDF (kept for later use) and suggest projects from its acknowledgments."""
    if "_suggestion" in pub.extra:
        return
    url = pdf_url(pub)
    pdf = None
    if url:
        try:
            pdf = ctx.http.get_pdf(url)
        except Exception as e:
            log(f"[projects] no PDF for {pub.title[:60]}: {e}")
    pub.extra["_pdf"] = pdf
    pub.extra["_suggestion"] = matcher.suggest(pdf)


def _decide_projects(ctx: Ctx, matcher: ProjectMatcher, pub: Pub, overrides: dict[str, list[str]] | None,
                     rep: Report, log=print) -> None:
    """Projects for a new page: confirmed by the user > given in manual.yaml > suggested from the PDF."""
    key = cid(pub.title)
    if overrides is not None and key in overrides:
        chosen = overrides[key]
    elif pub.extra.get("projects"):
        return                                   # manual entry: keep what the user wrote
    else:
        suggest_projects(ctx, matcher, pub, log)
        chosen = pub.extra["_suggestion"].projects
    for p in chosen:
        if p not in matcher.known:
            rep.attention.append(f"\"{pub.title}\": project tag `{p}` has no project page and is not in "
                                 "`config/projects.yaml` (typo?)")
    pub.extra["projects"] = list(dict.fromkeys(chosen))


def _apply_summary(pub: Pub, summaries: dict[str, str] | None, rep: Report) -> None:
    if not summaries:
        return
    for title, text in summaries.items():
        if text and titles_match(title, pub.title):
            text = " ".join(str(text).split())
            pub.extra["tldr"] = text if text.endswith((".", "!", "?")) else text + "."
            pub.extra["tldr_source"] = "manual"
            rep.stats["summaries used"] = rep.stats.get("summaries used", 0) + 1
            return


def _queue_news(news: dict, venue: Venue | None, folder: str, pub: Pub, site: Site, resolver: VenueResolver) -> None:
    if not venue or not venue.news or pub.extra.get("news") is False or (pub.preliminary and "manual" not in pub.sources):
        return
    if site.posts_citing(folder):
        return
    if venue.workshop_of:  # e.g. BlackboxNLP papers announced in the EMNLP post
        venue = resolver._make(venue.workshop_of, venue.year)
    entry = news.setdefault(venue.id, (venue, [], []))
    entry[1].append(folder)
    if pub.year == venue.year and pub.month:   # conference month, if the metadata has one
        entry[2].append(pub.month)


MAIN_EVENTS = {"acl", "emnlp", "naacl", "eacl", "aacl", "coling", "lrec", "konvens", "inlg", "sigdial"}


def _colocated(ctx: Ctx, pub: Pub, venue: Venue | None, venues_cfg: dict) -> None:
    """For ACL Anthology workshop papers, find the main conference the workshop was co-located with
    (the volume page links e.g. /events/acl-2025/) so the paper is announced in that post."""
    if not venue or not pub.anthology or venue.key in MAIN_EVENTS or venue.workshop_of:
        return
    vol = pub.anthology.rsplit(".", 1)[0]
    try:
        page = ctx.http.get(f"https://aclanthology.org/volumes/{vol}/", allow_404=True) or ""
    except Exception:
        return
    for key, year in re.findall(r'href="?/events/([a-z]+)-(\d{4})/', page):
        if key in MAIN_EVENTS and key != venue.key and int(year) == venue.year:
            venue.workshop_of = key
            return
