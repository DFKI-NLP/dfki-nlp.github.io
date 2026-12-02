"""Command line interface.

    python scripts/pubsync.py run [--dry-run] [--since 2025] [--authors a,b] [--sources acl,orcid] [--report FILE]
    python scripts/pubsync.py run --confirm  # ask y/n/ignore for each found paper
    python scripts/pubsync.py run --from-issue body.md   # import what was ticked in the candidates issue
    python scripts/pubsync.py run --confirm --summaries summaries.yaml   # with hand-written summaries
    python scripts/pubsync.py candidates [--issue body.md]  # list candidates as a GitHub task list
    python scripts/pubsync.py add            # interactively add an accepted-but-not-yet-public paper
    python scripts/pubsync.py post-info emnlp2026        # papers of a news post, for writing its text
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


def _ask_each(kind: str, pub) -> str:
    if kind != "new":
        return "no"
    print(f"\n{pub.title} ({pub.year or '?'})\n  {', '.join(pub.authors[:6])}"
          f"\n  {pub.container or '?'} · via {', '.join(pub.sources)}", file=sys.stderr)
    while True:
        a = input("  add? [y]es / [n]o, ask again next time / [i]gnore forever: ").strip().lower()
        if a[:1] in ("y", "n", "i"):
            return {"y": "yes", "n": "no", "i": "ignore"}[a[:1]]


def cmd_run(args) -> int:
    approve = None
    if args.from_issue:
        from .issue import approver_from_issue
        approve = approver_from_issue(Path(args.from_issue).read_text(encoding="utf-8"))
    elif args.confirm:
        approve = _ask_each
    summaries = None
    if args.summaries:
        data = yaml.safe_load(Path(args.summaries).read_text(encoding="utf-8")) or {}
        if isinstance(data, list):  # [{title: ..., summary: ...}, ...]
            data = {str(e["title"]): str(e["summary"]) for e in data if e and e.get("title") and e.get("summary")}
        summaries = {str(k): str(v) for k, v in data.items() if v}
    rep = run(sources=_csv(args.sources), authors=_csv(args.authors), since=args.since,
              dry_run=args.dry_run, do_enrich=not args.no_enrich, log=_log(args), approve=approve,
              summaries=summaries)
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
    body = render(rep, since)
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pubsync", description="Sync DFKI-NLP publications into the Hugo site.")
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
    sub.add_parser("add", help="interactively add a publication to manual.yaml and create its page").set_defaults(fn=cmd_add)
    args = ap.parse_args(argv)
    return args.fn(args)
