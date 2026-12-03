# pubsync: automatic publication & news updates

`pubsync` looks up the publications of the group members, creates missing
`content/publication/<folder>/` pages (`index.md` + `cite.bib`) and creates or updates one news post per
venue in `content/post/`.

## Monthly workflow (GitHub)

1. **On the 1st of each month**, `.github/workflows/pubsync.yml` collects new publications and opens an
   issue **"Publication candidates – <month>"** (label `pubsync-candidates`). Nothing is written to the
   site yet. The issue lists:
   - new publications as a checklist (authors, venue, where they were found, links),
   - changes applied without asking: manual entries from `manual.yaml`, and preliminary pages being
     upgraded once the official version is out,
   - papers listed only on Google Scholar (they can't be imported automatically; tick one to stop it
     from being reported again),
   - skipped papers (no tracked author) and source problems, for information.
2. **Tick** the publications that belong on the website, then **comment `/import`** on the issue.
   Only people with write access to the repository can do this.
3. `.github/workflows/pubsync-import.yml` creates the pages and news posts for the ticked papers. It adds
   the **unticked** ones to `config/ignore.yaml`, so they are not suggested again. Then it opens a
   pull request `pubsync-import-<issue>` → the website branch (`site.branch`) and closes the issue with a link to it.
4. **Review the PR** (news post texts, venues), then merge. Merging deploys the site as usual.

The candidate list can also be generated on demand: Actions → "Publication candidates" → *Run workflow*.
If an older candidates issue is still open, it is closed and replaced by the new one.
Papers that show up after the issue was created are neither imported nor ignored; they appear in the next list.

One-time repository settings: Settings → Actions → General → *Workflow permissions*: enable
"Allow GitHub Actions to create and approve pull requests". Optional secrets: `OPENREVIEW_USERNAME`,
`OPENREVIEW_PASSWORD`, `S2_API_KEY`, `ANTHROPIC_API_KEY` (paper summaries for news posts).

## Local use

```bash
python -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt
cp .env.example .env                                         # then fill in your local values (never committed)
.venv/bin/python scripts/pubsync.py candidates             # print the candidate checklist, write nothing
.venv/bin/python scripts/pubsync.py run --confirm          # ask yes / no / ignore-forever for each paper
.venv/bin/python scripts/pubsync.py run --dry-run          # show what would happen without asking
.venv/bin/python scripts/pubsync.py run --authors lisa-raithel --sources acl,orcid --since 2024 --confirm
.venv/bin/python scripts/pubsync.py add                    # enter an accepted, not yet public paper
```

Then check with `hugo server` or `.venv/bin/python scripts/pubsync.py build --destination /tmp/site`
(uses `PUBSYNC_HUGO` from `.env`) and commit/push to the website branch as usual.

**Local settings (`.env`, not committed):** values specific to your computer, and API credentials
for local runs. `.env.example` lists them: `PUBSYNC_HUGO` (local Hugo of the deploy workflow's version,
e.g. `conda run -n hugo hugo`), `S2_API_KEY`, `OPENREVIEW_USERNAME` / `OPENREVIEW_PASSWORD`,
`ANTHROPIC_API_KEY`. In the GitHub workflows the credentials come from the repository secrets instead.

### Local run with Claude Code

In Claude Code, run **`/pubsync-local`** (skill in `.claude/skills/pubsync-local/SKILL.md`). Claude
lists the candidates and asks which papers to import. It reads the chosen papers' PDFs and writes their
summaries, runs the import, writes a coherent text for each affected news post, and prepares a
branch for you to push. No API keys are needed. The building blocks, usable without Claude too:

```bash
.venv/bin/python scripts/pubsync.py run --from-issue candidates.md --summaries summaries.yaml
.venv/bin/python scripts/pubsync.py post-info emnlp2026            # papers of a post, as YAML
.venv/bin/python scripts/pubsync.py post-text emnlp2026 --text intro.md --title "…"
```

`summaries.yaml` maps paper titles to one-sentence summaries; they take priority over Semantic Scholar
and the Claude API. `post-text` replaces a post's text but keeps front matter, the citation list and
anything after it; the post then counts as hand-written (later automatic updates append to it). (`run` without `--confirm` imports
everything it finds.)

## Configuration (`scripts/pubsync/config/`)

| file | purpose |
|---|---|
| `authors.yaml` | who is tracked + their profile URLs per source (maintained by hand), `since` year, options |
| `manual.yaml`  | papers entered by hand (accepted but not public yet); `pubsync.py add` appends here |
| `venues.yaml`  | acronym/name/website per venue, used for venue detection and news posts |
| `ignore.yaml`  | titles / DOIs / ids that must never be imported (e.g. a namesake's paper) |

If you delete an unwanted page from a sync PR, add it to `ignore.yaml` or it will come back next month.

### Using the tool for another website

The code is the same for every site; what differs is in `config/` and the two workflow files. The
`site:` block in `authors.yaml` holds the group name used in news posts, the GitHub repository, the
branch the site is built from, the folder naming (`venue`: `hennig-emnlp2025-title`, `acl`:
`hennig-etal-2025-title`) and `require_projects`. With e.g. `require_projects: [TRAILS]`, only papers
whose acknowledgments name TRAILS (or one of its grant numbers in `projects.yaml`) are suggested.
The others are listed in a collapsed section of the issue: tick one to import it anyway; unticked
ones are ignored from then on. Papers without a PDF to check are in the main list, marked for a decision.

To set up another site, copy `.env.example`, `scripts/pubsync.py`, `scripts/pubsync/`, `scripts/requirements.txt`,
`.github/workflows/pubsync*.yml` and `.claude/skills/pubsync-local/`. Then adapt `config/` and the
branch name (`ref:` / `base:`) in the workflows. Code fixes have to be copied to every site.

## How it works

Only papers that have at least one of the authors in `authors.yaml` in their author list are imported.
Profile ids are never looked up automatically: the sync only queries the URLs listed in `authors.yaml`.

1. **Collect** for each author, in this order (earlier sources win when a paper is found several times):
   `manual`, `acl` (ACL Anthology), `dblp`, `scholar`, `semanticscholar`, `openreview`, `orcid`, `dfki`, `arxiv`.
2. **Merge** records of the same paper (DOI / arXiv / Anthology / OpenReview id, or near-identical title).
3. **Deduplicate** against all existing `content/publication/*` pages (same keys, from `index.md` and `cite.bib`).
4. **Enrich**: official BibTeX, abstract (Anthology page → arXiv → Semantic Scholar), Semantic Scholar TLDR, PDF and arXiv links.
5. **Write** `content/publication/<folder>/`, named after `site.folder_style`: `acl` like ACL Anthology keys (`castle-etal-2026-training`, `castle-hennig-2026-training`, `castle-2026-training`), or `venue` (`castle-emnlp2026-training`).
   `cite.bib` is the downloaded BibTeX (generated if the source had none). The `pubsync:` block in the
   front matter records status, venue and sources.
6. **News**: one post per venue, `content/post/<acronym>-<year>/`. Posts that already exist for the venue
   (also older names such as `emnlp2026`) are updated instead of creating a new one.
   - Generated posts keep their generated text between `<!-- pubsync:begin -->` and `<!-- pubsync:end -->`.
     It is rebuilt (title count, intro, one line per paper, cite list) when papers are added. Text
     outside the markers is never touched, so write your own introduction above the block, or delete
     the markers to take the post over completely.
   - Hand-written posts keep their text. The paper count in the title is increased ("Two papers …"
     → "Three papers …", "8 papers" → "9 papers"). A short paragraph per new paper goes before the
     citation list, e.g. *In addition, the paper "…" by Roller et al. has been accepted to the 6th
     Workshop on Gender Bias in Natural Language Processing (GeBNLP 2025). The paper analyzes …*,
     and the `{{< cite >}}` lines are appended. Counts in the existing intro text are not touched,
     so the PR report asks you to check that the intro still fits.
   - The one-sentence summaries come from, in this order:
     1. Semantic Scholar's TLDR. Set the `S2_API_KEY` secret: without a key, Semantic Scholar often
        answers "too many requests".
     2. A summary written by Claude (`claude-opus-5-5`) from the paper's PDF, or from the abstract if
        no PDF can be downloaded. Needs the `ANTHROPIC_API_KEY` secret; switch it off with
        `claude_summaries: false` in `authors.yaml`. Costs roughly $0.05–0.15 per paper (Opus 5.5:
        $4 per million input tokens; a 10-page PDF is about 15–30k tokens), and only papers without
        a TLDR are sent. For manual entries the PDF link you entered is sent as well.
     3. The abstract's contribution sentence ("We propose …" → "The paper proposes …").

     The summary is stored as `pubsync.tldr` (with `pubsync.tldr_source`) in the publication's front
     matter. Edit it there and the next regeneration of a generated post picks it up.
   - New posts are dated to the conference: `YYYY-MM-01` if the papers' metadata has a month,
     otherwise `YYYY-01-01`. If that date lies in the future, `publishDate` is set to today, because
     Hugo would otherwise hide the post until the conference. Extended posts keep their date.
   - No news posts for arXiv preprints, theses or journals not listed in `venues.yaml`.
   - `workshops_in_main_post: true` (in `authors.yaml`) announces Anthology workshop papers in the
     post of the co-located main conference (e.g. GeBNLP 2025 → ACL 2025).

### Project tags

Each new paper gets project tags (`projects:` in its front matter, linking it to `content/project/<tag>`):

- **Suggested** from the paper's PDF: only its acknowledgment / funding passages are searched for the
  names and grant numbers listed per project in `config/projects.yaml`. Tags without a project page
  are allowed (e.g. `PRIMA-AI`); add them to `projects.yaml` so spelling stays consistent.
- **Confirmed** before anything is written: in the candidates issue, each paper has a `Projects:` line
  you can edit before `/import`; in the local run, Claude asks; with `run --confirm` you are prompted.
  Manual entries keep the `projects` from `manual.yaml`.
- Funding the acknowledgments name that matches no tag (e.g. "KIBATIN (16SV9040)") is listed in the
  issue and the report, so you can add a tag for it.
- **Existing pages:** `pubsync.py projects-scan --since 2020 --out tags.yaml` suggests tags for pages
  without any (`--all`: also the others); edit the file, then `pubsync.py projects-apply tags.yaml`.
  Only the `projects:` line of each page is changed.

Please add grant numbers to `config/projects.yaml`: acknowledgments often give only the code.

### Papers that are accepted but not public yet

Use `pubsync.py add` or edit `manual.yaml`. The page is created with `pubsync.status: preliminary`
(and announced in the venue's news post). When the paper later appears on the Anthology, DBLP,
OpenReview etc., the page is **upgraded in place**. The official BibTeX, DOI, venue text and links are
filled in, and anything you entered (abstract, code link, projects, tags) is kept. Pages created as
arXiv preprints are upgraded the same way once the paper is published at a venue. Pages written by
hand (no `pubsync:` block) are never modified.

## Source status (tested 2026-12-02)

| source | status |
|---|---|
| ACL Anthology | ✅ works (author page → per-paper BibTeX, abstract from paper page) |
| ORCID | ✅ works (public API; BibTeX via the Anthology for ACL DOIs, else DOI content negotiation) |
| Google Scholar | ⚠ detection only. No API and truncated author lists, so papers found only there are listed in the report, not imported. Scholar may serve captchas at any time. |
| OpenReview | 🔑 needs an account: set repo secrets `OPENREVIEW_USERNAME` / `OPENREVIEW_PASSWORD` (the API now rejects anonymous clients). Only accepted papers are imported. |
| DBLP | ⚠ implemented, but dblp.org currently answers automated clients with a bot challenge (Anubis), so it is skipped and reported |
| arXiv | disabled as a source (`disabled_sources`): searching by name gives false positives. Still used to fetch the abstract/PDF of papers found elsewhere (by arXiv id or exact title). |
| DFKI | ❌ www.dfki.de is behind a Cloudflare bot check, so it is disabled (`disabled_sources`) |
| Semantic Scholar | ✅ works (author papers API; BibTeX via the Anthology / DOI where possible). Profiles can mix people with the same name, so use `strict_name: true` for common names. Without `S2_API_KEY` it is sometimes rate-limited. |

Blocked sources never break a run. They appear under "Source problems" in the report.
