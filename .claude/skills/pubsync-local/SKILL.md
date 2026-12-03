---
name: pubsync-local
description: Run the publication sync locally with Claude Code instead of the GitHub issue workflow - find new publications of the group, let the user choose, write paper summaries from the PDFs, import them, write coherent news post texts, and prepare a branch for the user to push. Use when the user asks to import/sync publications locally or to (re)write news post texts for papers.
---

# Local publication sync with Claude-written summaries and news posts

Same pipeline as the GitHub Actions (`scripts/pubsync/README.md`), but run in this repository, with
Claude writing the paper summaries and the news post texts. Site-specific values (group name, GitHub
repository, website branch, project filter) are in the `site:` block of `scripts/pubsync/config/authors.yaml`;
read it first. Below, `<branch>` and `<repo>` refer to its `branch` and `repo`. All commands run from the repository root
with the project venv (create it if missing):

```bash
python -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt
```

## 1. Branch and candidates

1. `git fetch origin && git checkout -b pubsync-local-<yyyy-mm> origin/<branch>` (never work on `<branch>` itself).
2. Write the candidate list to the scratchpad, not the repo:
   `.venv/bin/python scripts/pubsync.py candidates --quiet --issue <scratchpad>/candidates.md`
3. Show the user a compact numbered table (title, venue, tracked authors, **suggested projects**) of the
   "New publications", plus what is "Applied automatically", and ask in one question:
   - which numbers to import,
   - whether the suggested project tags are right (they come from the papers' acknowledgments; the
     `Projects:` line under each paper in the file; list the "Acknowledgments also name" funding too,
     so the user can decide to add a tag for it),
   - whether the rest should go to `ignore.yaml` (like unticked boxes in the issue) or be left to be
     suggested again.
   If `require_projects` is set, the file has a collapsed second list of papers whose acknowledgments
   don't name those projects: mention how many there are (they get ignored unless the user picks one).
   Papers without a PDF are in the main list, marked "no PDF found": point them out, since nobody
   checked their funding.
   Wait for the answer - never pick papers or projects yourself.
4. Turn the answer into the file: ticks (`- [ ]` → `- [x]` on the chosen `pubsync:new=…` lines) and the
   confirmed tags on each paper's `Projects:` line (comma-separated, `–` for none). If the rest should
   *not* be ignored, delete the unchosen `pubsync:new=` lines from the file instead of leaving them
   unticked (lines missing from the file are neither imported nor ignored). If the user wants a new
   tag for a funding project, add it to `scripts/pubsync/config/projects.yaml` (names + grant number
   from the acknowledgment) so future papers are matched too.

## 2. Paper summaries (one per chosen paper)

For each chosen paper, read the paper itself: download the PDF (link in the candidate list, or
`https://aclanthology.org/<id>.pdf`, `https://arxiv.org/pdf/<id>`) into the scratchpad with
`curl -sL -o …` and read it with the Read tool (use `pages` for long PDFs: abstract, introduction,
conclusion are usually enough). If no PDF is available, use the abstract.

Write `<scratchpad>/summaries.yaml` as `{exact paper title: summary}`. Each summary:
- 1-3 sentences, TLDR style, for NLP readers who have not read the paper;
- leads with what is most interesting: the main idea, a clever approach, a new problem or dataset,
  or a striking result (with a number if the paper has a memorable one);
- third person, present tense ("The paper shows …", or start with the method/dataset name);
- no hype words ("novel", "groundbreaking", "state-of-the-art" without a number), no citations, no markdown.

## 3. Import

```bash
.venv/bin/python scripts/pubsync.py run --quiet --from-issue <scratchpad>/candidates.md \
  --summaries <scratchpad>/summaries.yaml --report <scratchpad>/report.md
```

Check the report: new pages, news posts created/updated, "Needs attention". The summaries end up in
each page's front matter as `pubsync.tldr` (`tldr_source: manual`).

## 4. News post texts

For every post under "News posts created" / "News posts updated":

1. `.venv/bin/python scripts/pubsync.py post-info <post>`: venue, current text, the cited papers
   with title, authors, venue, summary, abstract and PDF link. `kept_after_citations` is kept
   automatically; don't repeat it.
2. Write a new text for the whole post (all cited papers, not only the new ones) to
   `<scratchpad>/<post>.md`:
   - A short, coherent introduction: how many papers from the group (`researchers` in the `site:` block) were accepted where
     (link the venue website, e.g. `[EMNLP 2026](https://2026.emnlp.org/)`), main/Findings/workshop
     split if relevant, and when/where the conference takes place if the current text says so.
   - Then one short paragraph per paper in TLDR style, 1-3 sentences: the main idea, a cool approach,
     a new problem, or an interesting result. Name the paper's title in quotes and the first author
     ("… by Castle et al."). Vary the sentence openings, connect the papers where it reads naturally
     (shared topic, same project), and don't just list.
   - Keep facts from the current text that are not derivable from the papers (dates, location,
     links to labs/projects, remarks about other groups' papers). Don't invent facts.
   - Plain markdown paragraphs, no headings, no citation shortcodes (they are kept automatically).
   New posts are dated to the conference (`YYYY-MM-01` from the papers' metadata, or `YYYY-01-01`;
   a future date gets `publishDate` = today so the post is visible now). Keep that date; extended
   posts keep their original date.
3. Update the post. Give a title whose paper count matches the post:
   `.venv/bin/python scripts/pubsync.py post-text <post> --text <scratchpad>/<post>.md --title "…"`
4. Show the user the new text and ask for changes before committing.

## 5. Branch for the user

1. Check that the site builds with the local Hugo (`PUBSYNC_HUGO` in `.env`, the deploy workflow's
   version), writing to the scratchpad so `public/` stays untouched:
   `.venv/bin/python scripts/pubsync.py build --destination <scratchpad>/build`, and confirm the new
   pages and posts exist under `<scratchpad>/build/publication/` and `…/post/`. If it reports that
   `PUBSYNC_HUGO` is not set, tell the user the build was not checked locally. Don't read `.env`
   yourself: it may contain API keys.
2. `git add content/publication content/post scripts/pubsync/config/ignore.yaml scripts/pubsync/config/projects.yaml` and commit
   ("Import publications (local run, <month year>)"), ending with the attribution lines the session asks for.
3. Tell the user the branch name and the PR link `https://github.com/<repo>/pull/new/<new branch>`.
   Push only if the user asks. Paste a short PR description (papers added, posts written/updated, ignored papers).
