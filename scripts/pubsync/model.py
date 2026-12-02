"""Publication record, name/title normalisation and BibTeX helpers."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import bibtexparser
from bibtexparser.bparser import BibTexParser
from pylatexenc.latex2text import LatexNodes2Text

_L2T = LatexNodes2Text()

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}


# --------------------------------------------------------------------------- text helpers

def delatex(s: str | None) -> str:
    """Convert a BibTeX/LaTeX string ("M{\\"o}ller", "{M}ulti{TACRED}") to plain unicode."""
    if not s:
        return ""
    try:
        s = _L2T.latex_to_text(s)
    except Exception:  # pragma: no cover - pylatexenc is very lenient, but be safe
        s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def ascii_fold(s: str) -> str:
    s = s.replace("ß", "ss").replace("ø", "o").replace("Ø", "O").replace("ł", "l")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", ascii_fold(t).lower())


def cid(title: str) -> str:
    """Stable short id of a paper (used as checkbox marker in the candidates issue)."""
    import hashlib
    return hashlib.sha1(norm_title(title).encode()).hexdigest()[:10]


def titles_match(a: str, b: str) -> bool:
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    # "Overview of the 10th ... 2025" vs "Overview of the 11th ... 2026": same template, different paper
    if re.findall(r"\d+", ascii_fold(a)) != re.findall(r"\d+", ascii_fold(b)):
        return False
    # tolerate small differences (punctuation, a changed word, subtitle tweaks)
    return min(len(na), len(nb)) > 20 and SequenceMatcher(None, na, nb).ratio() >= 0.93


def flip_name(name: str) -> str:
    """'Hennig, Leonhard' -> 'Leonhard Hennig'; strips DBLP disambiguation numbers."""
    name = re.sub(r"\s+\d{4}$", "", name.strip())
    if "," in name:
        last, first = [p.strip() for p in name.split(",", 1)]
        name = f"{first} {last}"
    return re.sub(r"\s+", " ", name).strip()


def name_key(name: str) -> str:
    """Loose key for author matching: 'first-initial + last name', accent-free."""
    parts = re.sub(r"[^a-z\s-]", "", ascii_fold(flip_name(name)).lower()).split()
    if not parts:
        return ""
    return f"{parts[0][0]} {parts[-1]}"


def full_name_key(name: str) -> str:
    """Strict key: full first name + last name ('philippe thomas'); initials-only names give ''."""
    parts = re.sub(r"[^a-z\s-]", "", ascii_fold(flip_name(name)).lower()).split()
    if len(parts) < 2 or len(parts[0].replace("-", "")) < 2:
        return ""
    return f"{parts[0]} {parts[-1]}"


def last_name(name: str) -> str:
    return flip_name(name).split()[-1] if name.strip() else ""


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", ascii_fold(s).lower()).strip("-")


def first_sentence(text: str, max_len: int = 300) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.+?[.!?])(\s+[A-Z(]|$)", text)
    s = m.group(1) if m else text
    return s if len(s) <= max_len else s[: max_len].rsplit(" ", 1)[0] + " …"


_CONTRIB = re.compile(
    r"^(?:(?:Here|To (?:this end|address (?:this|these)[^,]*)|In this (?:paper|work|study|article)|"
    r"Therefore|Thus|Specifically|Instead),?\s+)?(we|this (?:paper|work|study|article))\s+(\w+)(.*)$",
    flags=re.I | re.S)


def _third_person(verb: str) -> str:
    v = verb.lower()
    if v in ("are", "were", "have"):
        return {"are": "is", "were": "was", "have": "has"}[v]
    if v.endswith(("s", "sh", "ch", "x", "z", "o")):
        return verb + "es"
    if len(v) > 1 and v.endswith("y") and v[-2] not in "aeiou":
        return verb[:-1] + "ies"
    return verb + "s"


# verbs converted after "and"/"then"/","; words that are often nouns ("use cases", "test sets",
# "study design", "report", "release", "benchmark", "address") are deliberately left out
_VERBS = ["propose", "present", "introduce", "show", "demonstrate", "evaluate", "find", "analyze", "analyse",
          "provide", "compare", "investigate", "explore", "develop", "apply", "discuss", "describe",
          "examine", "identify", "achieve", "outperform", "conduct", "collect", "annotate", "assess",
          "observe", "argue", "highlight", "suggest", "construct", "create", "fine-tune", "finetune",
          "extend", "reveal", "establish", "quantify", "derive", "leverage", "publish"]


def summary_sentence(abstract: str, max_len: int = 350) -> str:
    """One sentence saying what the paper does, in third person, for news posts.
    Prefers the contribution sentence ("We propose …", "This paper presents …") over the
    background sentence the abstract usually starts with."""
    text = re.sub(r"\s+", " ", abstract or "").strip()
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", text)
    for s in sentences:
        m = _CONTRIB.match(s)
        if not m:
            continue
        subj, verb, rest = m.groups()
        if subj.lower() == "we":
            if verb.lower() in ("also", "then", "further", "first", "additionally"):  # "We also propose"
                nxt = rest.strip().split(" ", 1)
                if len(nxt) == 2:
                    verb, rest = nxt[0], " " + nxt[1]
            out = f"The paper {_third_person(verb)}{rest}"
        else:
            out = f"The paper {verb}{rest}"
        # coordinated verbs: "analyzes X and demonstrate Y" -> "and demonstrates Y"
        out = re.sub(r"((?:\band|\bthen|,)\s+)(" + "|".join(_VERBS) + r")\b",
                     lambda m: m.group(1) + _third_person(m.group(2)), out)
        out = re.sub(r"\b[Oo]ur\b", "its", out)
        out = re.sub(r"\bwe\b", "the authors", out)
        out = re.sub(r"\bus\b", "the authors", out)
        return out if len(out) <= max_len else out[:max_len].rsplit(" ", 1)[0] + " …"
    return first_sentence(text, max_len)


# --------------------------------------------------------------------------- record

@dataclass
class Pub:
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    month: int | None = None
    day: int | None = None
    entry_type: str = "inproceedings"   # BibTeX entry type
    container: str = ""                 # booktitle / journal
    publisher: str = ""
    address: str = ""
    abstract: str = ""
    doi: str = ""
    arxiv: str = ""
    anthology: str = ""
    openreview: str = ""
    dblp: str = ""
    url: str = ""                       # landing page
    pdf: str = ""
    bibtex: str = ""                    # raw downloaded BibTeX (preferred for cite.bib)
    bib_url: str = ""                   # where to fetch BibTeX lazily
    venue_hint: str = ""                # e.g. OpenReview "EMNLP 2026 Main", manual "EMNLP 2026"
    preliminary: bool = False           # preprint / manual entry, may later be upgraded
    detect_only: bool = False           # we only know it exists (e.g. Google Scholar)
    sources: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)  # manual overrides: projects, tags, url_code, ...
    found_for: set = field(default_factory=set)  # author slugs whose profile listed it

    @property
    def key(self) -> str:
        return norm_title(self.title)

    def same_as(self, other: "Pub") -> bool:
        for a, b in ((self.doi, other.doi), (self.arxiv, other.arxiv),
                     (self.anthology, other.anthology), (self.openreview, other.openreview)):
            if a and b and a.lower() == b.lower():
                return True
        return titles_match(self.title, other.title)

    def merge(self, other: "Pub") -> None:
        """Fill empty fields of self from other (self has priority)."""
        for f in ("year", "month", "day", "container", "publisher", "address", "abstract", "doi",
                  "arxiv", "anthology", "openreview", "dblp", "url", "pdf", "bibtex", "bib_url",
                  "venue_hint"):
            if not getattr(self, f) and getattr(other, f):
                setattr(self, f, getattr(other, f))
        if not self.authors or (len(other.authors) > len(self.authors) and self.detect_only):
            self.authors = list(other.authors)
        for k, v in other.extra.items():
            self.extra.setdefault(k, v)
        self.sources += [s for s in other.sources if s not in self.sources]
        self.found_for |= other.found_for
        self.preliminary = self.preliminary and other.preliminary
        self.detect_only = self.detect_only and other.detect_only

    @property
    def date(self) -> str:
        if not self.year:
            return ""
        return f"{self.year:04d}-{self.month or 1:02d}-{self.day or 1:02d}"


# --------------------------------------------------------------------------- BibTeX

def parse_bib(text: str) -> list[dict]:
    # bare month macros that are not standard BibTeX ("sept", "June") would make the parser fail
    text = re.sub(r"(\bmonth\s*=\s*)([A-Za-z]+)(\s*[,}\n])",
                  lambda m: f"{m.group(1)}{{{m.group(2)}}}{m.group(3)}", text)
    parser = BibTexParser(common_strings=True, interpolate_strings=True,
                          ignore_nonstandard_types=False)
    return bibtexparser.loads(text, parser=parser).entries


def month_num(m: str | None) -> int | None:
    if not m:
        return None
    m = str(m).strip().lower()
    if m.isdigit():
        return int(m) if 1 <= int(m) <= 12 else None
    for name, i in MONTHS.items():
        if name.startswith(m[:3]):
            return i
    return None


def pub_from_bib(entry: dict, raw: str, source: str) -> Pub:
    authors = [flip_name(delatex(a)) for a in re.split(r"\s+and\s+", entry.get("author", "")) if a.strip()]
    year = entry.get("year", "")
    url = entry.get("url", "")
    pub = Pub(
        title=delatex(entry.get("title", "")).rstrip("."),
        authors=authors,
        year=int(year) if str(year).isdigit() else None,
        month=month_num(entry.get("month")),
        entry_type=entry.get("ENTRYTYPE", "misc").lower(),
        container=delatex(entry.get("booktitle") or entry.get("journal") or ""),
        publisher=delatex(entry.get("publisher", "")),
        address=delatex(entry.get("address", "")),
        abstract=delatex(entry.get("abstract", "")),
        doi=entry.get("doi", "").strip(),
        url=url,
        bibtex=raw.strip(),
        sources=[source],
    )
    eprint = entry.get("eprint", "")
    if eprint and "arxiv" in (entry.get("archiveprefix", "") + entry.get("eprinttype", "")).lower():
        pub.arxiv = eprint
    m = re.search(r"aclanthology\.org/([0-9]{4}\.[a-z0-9-]+\.\d+)", url)
    if m:
        pub.anthology = m.group(1)
    m = re.search(r"arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5})", url)
    if m and not pub.arxiv:
        pub.arxiv = m.group(1)
    if pub.doi.lower().startswith("10.48550/arxiv."):
        pub.arxiv = pub.arxiv or pub.doi.split(".", 2)[-1].split("arxiv.")[-1]
    return pub


def _bib_escape(s: str) -> str:
    return re.sub(r"(?<!\\)([&%#_])", r"\\\1", s)


def make_bib(pub: Pub) -> str:
    """Generate a BibTeX entry for records that came without one."""
    first = slug(last_name(pub.authors[0])) if pub.authors else "anon"
    word = next((w for w in slug(pub.title).split("-") if len(w) > 3), "paper")
    key = f"{first}-etal-{pub.year or 'XXXX'}-{word}" if len(pub.authors) > 2 else f"{first}-{pub.year or 'XXXX'}-{word}"
    etype = pub.entry_type or "misc"
    fields = [("title", pub.title),
              ("author", " and ".join(f"{last_name(a)}, {' '.join(flip_name(a).split()[:-1])}".strip(", ")
                                      for a in pub.authors))]
    if pub.container:
        fields.append(("journal" if etype == "article" else "booktitle", pub.container))
    if pub.year:
        fields.append(("year", str(pub.year)))
    if pub.month:
        fields.append(("month", list(MONTHS)[pub.month - 1][:3]))
    for f in ("publisher", "address", "doi", "url"):
        if getattr(pub, f):
            fields.append((f, getattr(pub, f)))
    if pub.arxiv and etype == "misc":
        fields += [("eprint", pub.arxiv), ("archivePrefix", "arXiv")]
    if pub.abstract:
        fields.append(("abstract", pub.abstract))
    body = ",\n".join(f"    {k} = {{{v if k in ('url', 'doi') else _bib_escape(v)}}}" for k, v in fields)
    return f"@{etype}{{{key},\n{body}\n}}\n"
