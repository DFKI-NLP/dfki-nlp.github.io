"""Command line interface.

    python scripts/pubsync.py run [--dry-run] [--since 2025] [--authors a,b] [--sources acl,orcid] [--report FILE]
    python scripts/pubsync.py run --confirm  # ask y/n/ignore for each found paper
    python scripts/pubsync.py run --from-issue body.md   # import what was ticked in the candidates issue
    python scripts/pubsync.py run --confirm --summaries summaries.yaml   # with hand-written summaries
    python scripts/pubsync.py candidates [--issue body.md]  # list candidates as a GitHub task list
    python scripts/pubsync.py add            # interactively add an accepted-but-not-yet-public paper
    python scripts/pubsync.py post-info emnlp2026        # papers of a news post, for writing its text
    python scripts/pubsync.py projects-scan --out tags.yaml   # suggest project tags for existing pages
    python scripts/pubsync.py projects-apply tags.yaml        # write the (edited) tags into the pages
    python scripts/pubsync.py post-text emnlp2026 --text intro.md [--title "…"]   # replace the post text
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

import yaml

from .pipeline import CONFIG, ROOT, load_yaml, run


def _csv(s: str | None) -> list[str] | None:
    return [x.strip() for x in s.split(",") if x.strip()] if s else None


def _log(args):
    return (lambda *_: None) if args.quiet else (lambda m: print(m, file=sys.stderr))


def _asker(projects: dict):
    """--confirm: ask y/n/ignore for each paper, and for the project tags of the accepted ones."""
    from .model import cid

    def ask(kind: str, pub) -> str:
        if kind != "new":
            return "no"
        sug = pub.extra.get("_suggestion")
        print(f"\n{pub.title} ({pub.year or '?'})\n  {', '.join(pub.authors[:6])}"
              f"\n  {pub.container or '?'} · via {', '.join(pub.sources)}", file=sys.stderr)
        if sug and sug.unknown:
            print(f"  acknowledgments also name: {', '.join(sug.unknown)}", file=sys.stderr)
        while True:
            a = input("  add? [y]es / [n]o, ask again next time / [i]gnore forever: ").strip().lower()
            if a[:1] in ("y", "n", "i"):
                break
        if a[:1] == "y":
            default = ", ".join(sug.projects) if sug else ""
            v = input(f"  projects (comma-separated, '-' for none) [{default}]: ").strip()
            projects[cid(pub.title)] = [p.strip() for p in re.split(r"[,;]", v or default) if p.strip() not in ("", "-")]
        return {"y": "yes", "n": "no", "i": "ignore"}[a[:1]]
    return ask


def cmd_run(args) -> int:
    approve, projects = None, None
    if args.from_issue:
        from .issue import approver_from_issue, projects_from_issue
        body = Path(args.from_issue).read_text(encoding="utf-8")
        approve, projects = approver_from_issue(body), projects_from_issue(body)
    elif args.confirm:
        projects = {}
        approve = _asker(projects)
    summaries = None
    if args.summaries:
        data = yaml.safe_load(Path(args.summaries).read_text(encoding="utf-8")) or {}
        if isinstance(data, list):  # [{title: ..., summary: ...}, ...]
            data = {str(e["title"]): str(e["summary"]) for e in data if e and e.get("title") and e.get("summary")}
        summaries = {str(k): str(v) for k, v in data.items() if v}
    rep = run(sources=_csv(args.sources), authors=_csv(args.authors), since=args.since,
              dry_run=args.dry_run, do_enrich=not args.no_enrich, log=_log(args), approve=approve,
              summaries=summaries, projects=projects)
    md = rep.markdown(args.dry_run)
    print(md)
    if args.report:
        Path(args.report).write_text(md, encoding="utf-8")
    return 0


def cmd_candidates(args) -> int:
    from .issue import has_work, render
    rep = run(sources=_csv(args.sources), authors=_csv(args.authors), since=args.since,
              log=_log(args), collect_only=True)
    since = args.since or int(load_yaml("authors.yaml").get("since", 2025))
    from .projects import ProjectMatcher
    matcher = ProjectMatcher(load_yaml("projects.yaml"), ROOT / "content" / "project")
    body = render(rep, since, sorted(matcher.known, key=str.lower))
    print(f"{len(rep.candidates)} new candidate(s), {len(rep.pending)} automatic change(s), "
          f"{len(rep.scholar_only)} Scholar-only listing(s)", file=sys.stderr)
    if args.issue:
        if has_work(rep):
            Path(args.issue).write_text(body, encoding="utf-8")
        else:
            Path(args.issue).unlink(missing_ok=True)
            print("Nothing to do: no issue file written.", file=sys.stderr)
    else:
        print(body)
    return 0


# --------------------------------------------------------------------------- add

def _ask(prompt: str, default: str = "") -> str:
    v = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def cmd_add(args) -> int:
    print("Add a publication manually (e.g. accepted, but not yet public). Empty answers are skipped.\n")
    title = _ask("Title")
    if not title:
        print("A title is required.")
        return 1
    authors = [a.strip() for a in _ask("Authors (comma-separated, 'First Last')").split(",") if a.strip()]
    venue = _ask("Venue acronym + year, e.g. 'EMNLP 2026'")
    venues = load_yaml("venues.yaml")
    m = re.match(r"\s*([A-Za-z][\w-]*)\s*(\d{4})?", venue or "")
    vinfo = venues.get(m.group(1).lower(), {}) if m else {}
    default_pub = f"{vinfo['name']} ({venue})" if vinfo.get("name") else ""
    publication = _ask("Full publication name", default_pub)
    ptype = _ask("Type (paper-conference / article-journal / article / thesis)", "paper-conference")
    when = _ask("Date (YYYY-MM-DD, e.g. conference start)", date.today().isoformat())
    url = _ask("URL (e.g. OpenReview forum link)")
    pdf = _ask("PDF link")
    code = _ask("Code link")
    projects = [p.strip() for p in _ask("Projects (folder names in content/project, comma-separated)").split(",") if p.strip()]
    print("Abstract (paste, finish with an empty line):")
    lines = []
    while True:
        line = input()
        if not line.strip():
            break
        lines.append(line.strip())
    entry = {"title": title, "authors": authors, "venue": venue, "publication": publication, "type": ptype,
             "date": when, "abstract": " ".join(lines), "url": url, "pdf": pdf, "code": code,
             "projects": projects, "status": "preliminary"}
    om = re.search(r"openreview\.net/forum\?id=([\w-]+)", url or "")
    if om:
        entry["openreview"] = om.group(1)
    entry = {k: v for k, v in entry.items() if v not in ("", [], None)}
    path = CONFIG / "manual.yaml"
    text = path.read_text(encoding="utf-8") if path.exists() else "publications:\n"
    if re.search(r"^publications:\s*\[\]\s*$", text, flags=re.M):
        text = re.sub(r"^publications:\s*\[\]\s*$", "publications:", text, flags=re.M)
    item = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=10_000)
    text = text.rstrip("\n") + "\n" + "\n".join("  " + l if l else l for l in item.splitlines()) + "\n"
    path.write_text(text, encoding="utf-8")
    print(f"\nSaved to {path.relative_to(ROOT)}. Creating the page now…\n")
    rep = run(sources=["manual"], do_enrich=False, log=lambda *_: None)
    print(rep.markdown(False))
    return 0


def _post_path(name: str) -> Path:
    p = Path(name)
    if p.name == "index.md":
        return p
    p = ROOT / "content" / "post" / Path(name).name / "index.md"
    if not p.exists():
        raise SystemExit(f"no news post {p}")
    return p


def cmd_post_info(args) -> int:
    from .site import Site
    info = Site(ROOT, dry_run=True).post_info(_post_path(args.post))
    print(yaml.safe_dump(info, sort_keys=False, allow_unicode=True, width=120))
    return 0


def cmd_post_text(args) -> int:
    from .site import Site
    text = Path(args.text).read_text(encoding="utf-8") if args.text != "-" else sys.stdin.read()
    if not text.strip():
        raise SystemExit("empty text")
    path = _post_path(args.post)
    Site(ROOT).set_post_text(path, text, title=args.title)
    print(f"updated {path.relative_to(ROOT)}")
    return 0


def cmd_projects_scan(args) -> int:
    """Suggest project tags for existing publication pages from their PDFs' acknowledgments."""
    from .net import Http
    from .projects import ProjectMatcher
    from .site import Site, read_front
    matcher = ProjectMatcher(load_yaml("projects.yaml"), ROOT / "content" / "project")
    http = Http()
    site = Site(ROOT, dry_run=True)
    out, no_pdf = {}, []
    for e in site.pubs:
        if (e.year or 0) < args.since:
            continue
        fm, _ = read_front(site.pub_dir / e.folder / "index.md")
        current = [str(p) for p in fm.get("projects") or []]
        if current and not args.all:
            continue
        url = fm.get("url_pdf") or ""
        if not url and e.ids.get("anthology"):
            url = f"https://aclanthology.org/{e.ids['anthology']}.pdf"
        elif not url and e.ids.get("arxiv"):
            url = f"https://arxiv.org/pdf/{e.ids['arxiv']}"
        pdf = None
        if url:
            try:
                pdf = http.get_pdf(url)
            except Exception:
                pdf = None
        if not pdf:
            no_pdf.append(e.folder)
            continue
        sug = matcher.suggest(pdf)
        if not sug.unknown and set(sug.projects) <= set(current):
            continue
        print(f"{e.folder}: {', '.join(sug.projects) or '-'}"
              + (f"  (also named: {', '.join(sug.unknown)})" if sug.unknown else ""), file=sys.stderr)
        entry = {"title": fm.get("title", ""), "current": current,
                 "projects": list(dict.fromkeys(current + sug.projects))}
        if sug.unknown:
            entry["also_named"] = sug.unknown
        out[e.folder] = entry
    header = ("# Suggested project tags for existing publications (from the acknowledgments in their PDFs).\n"
              "# Edit `projects` (the full list the page should have), delete entries you don't want to change,\n"
              "# then run: python scripts/pubsync.py projects-apply <this file>\n"
              f"# Pages without a downloadable PDF ({len(no_pdf)}): {', '.join(no_pdf)}\n\n")
    Path(args.out).write_text(header + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=120),
                              encoding="utf-8")
    print(f"{len(out)} page(s) with suggestions written to {args.out}", file=sys.stderr)
    return 0


def cmd_projects_apply(args) -> int:
    from .site import Site
    site = Site(ROOT)
    data = yaml.safe_load(Path(args.file).read_text(encoding="utf-8")) or {}
    n = 0
    for folder, entry in data.items():
        path = site.pub_dir / folder / "index.md"
        if not path.exists() or not isinstance(entry, dict) or "projects" not in entry:
            print(f"skipped {folder}", file=sys.stderr)
            continue
        if site.set_projects(path, [str(p) for p in entry["projects"] or []]):
            n += 1
    print(f"updated {n} page(s)")
    return 0


def cmd_build(args) -> int:
    """Build the site with the local Hugo from PUBSYNC_HUGO (.env) into a scratch folder."""
    import os
    import shlex
    import subprocess
    cmd = os.environ.get("PUBSYNC_HUGO", "").strip()
    if not cmd:
        print("PUBSYNC_HUGO is not set in .env (see .env.example): site build not checked.")
        return 2
    parts = shlex.split(cmd)
    parts[0] = os.path.expanduser(parts[0])
    try:
        done = subprocess.run(parts + ["--quiet", "--destination", str(Path(args.destination).resolve())], cwd=ROOT)
    except FileNotFoundError as e:
        print(f"PUBSYNC_HUGO: command not found ({e})")
        return 2
    finally:
        (ROOT / ".hugo_build.lock").unlink(missing_ok=True)
    return done.returncode


def main(argv=None) -> int:
    from .settings import load_env
    load_env()
    ap = argparse.ArgumentParser(prog="pubsync", description="Sync the group's publications into the Hugo site.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="fetch new publications and write pages/news posts")
    r.add_argument("--dry-run", action="store_true", help="only report what would be done")
    r.add_argument("--since", type=int, help="ignore publications before this year (default: authors.yaml)")
    r.add_argument("--authors", help="comma-separated author slugs (default: all in authors.yaml)")
    r.add_argument("--sources", help="comma-separated subset of: manual,acl,dblp,scholar,semanticscholar,openreview,orcid,dfki,arxiv")
    r.add_argument("--no-enrich", action="store_true", help="skip abstract/PDF lookups")
    r.add_argument("--report", help="also write the markdown report to this file")
    r.add_argument("--quiet", action="store_true")
    r.add_argument("--summaries", metavar="FILE",
                   help="YAML {paper title: one-sentence summary}; used instead of Semantic Scholar / Claude API summaries")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--confirm", action="store_true", help="ask for each found publication before adding it")
    g.add_argument("--from-issue", metavar="FILE",
                   help="add only the publications ticked in this candidates-issue body; unticked ones go to ignore.yaml")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("candidates", help="list new publications as a GitHub task list, write nothing to the site")
    c.add_argument("--issue", metavar="FILE", help="write the issue body here (only if there is something to do)")
    c.add_argument("--since", type=int)
    c.add_argument("--authors")
    c.add_argument("--sources")
    c.add_argument("--quiet", action="store_true")
    c.set_defaults(fn=cmd_candidates)
    pi = sub.add_parser("post-info", help="print a news post's papers (titles, abstracts, summaries) as YAML")
    pi.add_argument("post", help="post folder name, e.g. emnlp2026")
    pi.set_defaults(fn=cmd_post_info)
    pt = sub.add_parser("post-text", help="replace a news post's text, keeping front matter and citations")
    pt.add_argument("post", help="post folder name, e.g. emnlp2026")
    pt.add_argument("--text", required=True, metavar="FILE", help="markdown file with the new text ('-' = stdin)")
    pt.add_argument("--title", help="new post title (optional)")
    pt.set_defaults(fn=cmd_post_text)
    ps = sub.add_parser("projects-scan", help="suggest project tags for existing publications (writes a YAML file)")
    ps.add_argument("--since", type=int, default=2020, help="only publications from this year on (default 2020)")
    ps.add_argument("--all", action="store_true", help="also pages that already have project tags")
    ps.add_argument("--out", required=True, metavar="FILE")
    ps.set_defaults(fn=cmd_projects_scan)
    pa = sub.add_parser("projects-apply", help="write the project tags from a projects-scan file into the pages")
    pa.add_argument("file")
    pa.set_defaults(fn=cmd_projects_apply)
    sub.add_parser("add", help="interactively add a publication to manual.yaml and create its page").set_defaults(fn=cmd_add)
    b = sub.add_parser("build", help="build the site with the local Hugo from PUBSYNC_HUGO in .env (a check, not a deploy)")
    b.add_argument("--destination", required=True, metavar="DIR", help="output folder (not public/)")
    b.set_defaults(fn=cmd_build)
    args = ap.parse_args(argv)
    return args.fn(args)
