"""Read rule pages: one text file per policy, decision or answer, as exported from a wiki or written by hand."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

IN_EFFECT = {"approved", "accepted", "active", "final", "in effect", "published", "valid"}
ENDED = {"superseded", "deprecated", "retired", "withdrawn", "obsolete", "ended", "expired", "archived", "replaced"}
NOT_APPROVED = {"draft", "proposal", "proposed", "in review", "review", "rejected", "open", "pending"}

# Different sources name the same field differently.
FIELDS = {
    "status": "status", "state": "status", "owner": "owner", "decided by": "owner", "deciders": "owner", "title": "title", "type": "kind",
    "in effect from": "start", "effective from": "start", "effective_from": "start", "valid from": "start",
    "until": "until", "in effect until": "until", "effective to": "until", "effective_to": "until", "valid until": "until", "valid to": "until",
    "replaces": "replaces", "supersedes": "replaces", "replaced by": "replaced_by", "superseded by": "replaced_by", "superseded_by": "replaced_by",
    "still governs": "still", "still_governs": "still", "review by": "review", "review_by": "review", "id": "id", "function": "function", "business function": "function",
    "in doubt since": "doubt",
}
HEADING = re.compile(r"^#\s+(?:([A-Za-z][\w.]*-\d[\w-]*)\s*[:\-–]\s*)?(.+?)\s*$")
IDENT = re.compile(r"\w[\w.]*(?:-\w[\w.]*)+|\w*\d\w*")            # RET-2101, refund-policy, 0007
FIELD = re.compile(r"\s*[*_`]*[^\W\d_][\w /().&'’-]{0,40}[*_`]*:")               # 'Owner:', 'Backed-by:', 'Applies to (who):'
DATE = r"(?:(\d{4})-(\d\d)-(\d\d)(?:T[\d:.+Z-]*)?|(\d{1,2})\.(\d{1,2})\.(\d{4}))"
QUOTE = 1200                         # characters of a page that the files for agents quote; the page itself is one read away
DECISIVE = ("status", "start", "until", "replaces", "replaced_by", "still")               # fields that decide whether a rule holds
DIGEST = re.compile(r"[0-9a-f]{16}(?:\+[0-9a-f]{16})?")
WORDING = re.compile(rf"({DIGEST.pattern})(?:=({DIGEST.pattern}))?")
NOTHING = {"", "-", "--", "none", "n/a", "na", "no", "nobody", "tbd", "?"}


@dataclass(frozen=True)
class Page:
    id: str
    title: str
    path: Path
    body: str                      # the text without its header lines
    kind: str = ""
    status: str = ""               # as written, lower case; empty when the page does not say
    owner: str = ""
    start: str = ""
    until: str = ""
    review: str = ""
    replaces: tuple[str, ...] = field(default=())
    replaced_by: str = ""
    still: str = ""                # which old cases a replaced or ended rule keeps governing, in the words of the page
    digest: str = ""               # identifies the title and text that a person confirmed
    whole: str = ""                # the same for the whole file; rules.lock files written before terms() hold this one
    unread: tuple[str, ...] = field(default=())       # header fields whose value could not be understood
    doubt: str = ""                # since when the owner doubts the rule; it still holds, and everybody should see that
    function: str = ""             # the part of the business that owns the rule: Billing, Returns; like the owner no part of what is confirmed


def digest(text: str) -> str:
    """White space does not count, every other character does."""
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()[:16]


def _words(text: str) -> str:
    """The text without what a formatter such as Prettier changes: list signs, emphasis, the width of tables. '5 * 3' and '- 5' stay as they are."""
    text = re.sub(r"(?m)^[ \t]*(?:(?:\*|[-+](?![ \t]+[\d.,]))[ \t]+|\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$)", " ", text)
    return re.sub(r"\s*\|\s*", "|", re.sub(r"(?<!\w)[*_]{1,3}(?=\S)|(?<=\S)[*_]{1,3}(?!\w)", "", text))


def excerpt(body: str) -> str:
    """What the files for agents quote of a page. The digest covers it, so changing QUOTE voids the confirmations of long pages."""
    return body if len(body) <= QUOTE else body[:QUOTE].rsplit(" ", 1)[0] + " [...]"


def mark(title: str, body: str, kind: str = "") -> str:
    """The digest of a page. Long pages get a second one for the excerpt, so that a file for agents can be checked without the page."""
    full = digest(_words(f"{title}\n{body}") + (f"\nType: {kind}" if kind and kind != "answer" else ""))
    return full if excerpt(body) == body and full == quoted(title, body) else f"{full}+{quoted(title, excerpt(body))}"


def quoted(title: str, text: str) -> str:
    return digest(_words(f"{title}\n{text}"))


def _pairs(line: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Known fields of 'Status: approved | Owner: Billing | Limit: 50 EUR', and the parts that are not known fields."""
    known, other = [], []
    for part in line.split("|"):
        key, sep, value = part.partition(":")
        name = FIELDS.get(re.sub(r"[*_`]", "", key).strip().lower()) or FIELDS.get(key.strip().lower())
        if sep and name:
            value = re.sub(r"[*`\"']", "", value).strip()
            known.append((name, "" if value.lower() in NOTHING else value))
        elif part.strip():
            other.append(part.strip())
    return known, other


def _date(value: str) -> str:
    """2026-02-01 from '2026-02-01', '01.02.2026' or '2026-02-01T00:00'; empty when it is no date."""
    m = re.match(DATE, value)
    try:
        day = dt.date(*(int(x) for x in ((m[1], m[2], m[3]) if m[1] else (m[6], m[5], m[4])))) if m else None      # there is no 2026-02-30
    except ValueError:
        return ""
    return day.isoformat() if day and day.year >= 1900 else ""


def _idents(value: str) -> tuple[str, ...]:
    """The pages that 'RET-1200 (text of 2025), RET-1201' names. What stands in brackets counts only when nothing else is there."""
    return tuple(IDENT.findall(re.sub(r"\([^()]*\)", "", value)) or IDENT.findall(value))


def day_before(day: str) -> str:
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


def _status(text: str) -> str:
    """'accepted' from '**Accepted** 2024-01-05' or 'Accepted by the board'; the whole text when it does not start with words."""
    low = " ".join(re.sub(r"[*_`]", "", text).lower().split())
    m = re.match(r"([a-z][a-z ]*?)\s*(?=$|[.,;:(\[\-–]|\d|\b(?:by|on|since|from|as of)\b)", low)
    return m[1] if m else low


def _understood(name: str, value: str) -> bool:
    """False when a header field says more than standingrule reads from it. 'Status: approved only for wholesale' must not be shortened silently."""
    if name == "status":                                                                       # a date after the word says nothing more
        return _status(value) == re.sub(rf"[\s(,]*{DATE}\)?$", "", value.strip().lower())
    if name in ("start", "until", "review", "doubt"):
        return not value or bool(re.fullmatch(DATE, value) and _date(value))
    if name in ("replaces", "replaced_by"):
        return not re.search(r"\w", re.sub(r"\band\b", "", IDENT.sub("", value))) and (name == "replaces" or len(IDENT.findall(value)) < 2)
    return True


def parse(text: str, path: Path) -> Page:
    """Read one page. Nothing on it is dropped: what is not understood as a header stays in the text or is listed in `unread`."""
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").split("\n")
    meta: dict[str, str] = {}
    title = ident = ""
    body_from = 0
    kept: list[str] = []                                                                       # header parts that say more than was read; they stand before the text
    others: list[str] = []                                                                     # fields of one's own; they stand after the text, so that a long page never loses its rule to them

    def take(line: str) -> None:
        for part in line.split("|"):
            known, other = _pairs(part)
            for name, value in known:
                if meta.setdefault(name, value) != value or not _understood(name, value):
                    kept.append(part.strip())
            others.extend(other)

    if lines and lines[0].strip() == "---" and "---" in [x.strip() for x in lines[1:60]]:      # front matter
        end = next(i for i, x in enumerate(lines[1:], 1) if x.strip() == "---")
        for i in range(1, end):
            if lines[i].lstrip().startswith("- ") and FIELDS.get(lines[i - 1].partition(":")[0].strip().lower()) in ("replaces", "replaced_by") and lines[i - 1].rstrip().endswith(":"):
                more = [x.strip()[2:] for x in lines[i:end]]                                   # a YAML list: `replaces:` and `- ADR-0003` below it
                more = more[:next((n for n, x in enumerate(lines[i:end]) if not x.lstrip().startswith("- ")), len(more))]
                meta.pop(FIELDS[lines[i - 1].partition(":")[0].strip().lower()], None)
                take(f"{lines[i - 1].rstrip()} {', '.join(more)}")
                lines[i:i + len(more)] = [""] * len(more)
            elif lines[i]:
                take(lines[i])
        body_from = end + 1

    above: list[str] = []                                                                      # headings, and fields that standingrule does not know, between the title and the next header line
    own = False                                                                                # the last paragraph held only such fields
    stop = min(len(lines), body_from + 40)

    def settle() -> None:
        kept.extend(x for x in above if x.startswith("#"))
        others.extend(x for x in above if not x.startswith("#"))
        above.clear()

    for i in range(body_from, stop):
        line = lines[i]
        m = HEADING.match(line)
        if m and not title:
            ident, title, body_from = m[1] or "", m[2], i + 1
            settle()
            continue
        found = _pairs(line)[0]
        header = all(FIELD.match(x) for x in line.split("|") if x.strip())                     # not prose
        if found and header and all(len(x) < 200 for x in line.split("|") if _pairs(x)[0]):
            settle()
            own = False
            take(line)
            body_from = i + 1
        elif not (line.startswith("#") and "status" in meta) and (line.startswith("#") or header and line.strip()):
            above.append(line)
            own = not line.startswith("#")
        elif line.strip() or own and meta:                                                     # a paragraph of own fields below the header is text
            stop = i
            break
    missed = []
    for i in range(stop, min(len(lines), body_from + 40)):                                     # `Until:` below the text would otherwise count for nothing, and nobody would know
        if lines[i].startswith(("## ", "```", "~~~")):
            break
        missed += [f"{part.strip()[:60]}" for part in lines[i].split("|") if FIELD.match(part) for name, value in _pairs(part)[0] if value and name in DECISIVE and meta.get(name) != value and _understood(name, value)]

    if "status" not in meta:                                                                   # decision records: '## Status' then a word
        section = re.search(r"(?mis)^#+\s*status\s*\n(.*?)(?=^#|\Z)", text)
        first = next((x for x in section[1].split("\n") if x.strip()), "") if section else ""
        if first:
            meta["status"] = first
            by = re.search(r"(?i)superseded by\s+\[?([A-Za-z][\w.]*-\d[\w-]*)", section[1])
            if by:
                meta["replaced_by"] = by[1]

    numbered = re.match(r"(\d{3,5})-(?!\d\d-\d\d)", path.stem)                                 # 0007-use-x.md, but not 2026-01-31-x.md
    ident = meta.get("id") or ident or (f"ADR-{numbered[1]}" if numbered else path.stem)
    if not re.fullmatch(r"\w[\w.-]*", ident):                                                  # ids become file names and reach agents
        ident = re.sub(r"[^\w.-]+", "-", ident).strip("-.") or "page"
    unread = [f"'{x}' stands below the text and is not read; move it to the other header lines under the title" for x in missed]
    for key, label in (("start", "In effect from"), ("until", "Until"), ("review", "Review by"), ("doubt", "In doubt since")):
        written = meta.get(key, "")
        meta[key] = _date(written)
        if written and not meta[key]:
            unread.append(f"'{label}: {written[:40]}' is not a date I can read (use YYYY-MM-DD)")
        elif written and not _understood(key, written):
            unread.append(f"'{label}: {written[:60]}' is not a date alone; {meta[key]} was taken from it. Write only the date, and the rest into the text")
    status = _status(meta.get("status", ""))
    if status and status not in IN_EFFECT | ENDED | NOT_APPROVED:
        unread.append(f"status '{status[:40]}' is not one I know")
    replaces = _idents(meta.get("replaces", ""))
    replaced_by = IDENT.search(meta.get("replaced_by", ""))
    if meta.get("replaced_by") and not replaced_by:
        unread.append(f"'Replaced by: {meta['replaced_by'][:40]}' does not name a page")
    if meta.get("title") and title and meta["title"] != title:
        kept.append(title)
    title, body = meta.get("title") or title or path.stem, "\n".join([*kept, *([""] if kept else []), *lines[body_from:], *([""] if others else []), *others]).strip()
    return Page(id=ident, title=title, path=path, body=body,
                kind=meta.get("kind", "").lower(), status=status, owner=meta.get("owner", ""),
                start=meta["start"], until=meta["until"], review=meta["review"], replaces=replaces,
                replaced_by=replaced_by[0] if replaced_by else "", still=" ".join(meta.get("still", "").split()),
                digest=mark(title, body, meta.get("kind", "").lower()), whole=digest(text), unread=tuple(unread), doubt=meta["doubt"], function=meta.get("function", ""))


def terms(page: Page) -> str:
    """When and for whom a rule counts, in one line for rules.lock: 'In effect from: 2026-02-01 | Replaces: RET-1200'. Owner and review date are not part of it."""
    status = "" if page.status in IN_EFFECT or not page.status else "ended" if page.status in ENDED else page.status if page.status in NOT_APPROVED else "unknown"
    pairs = [("Status", status), ("In effect from", page.start), ("Until", page.until), ("Replaces", ", ".join(page.replaces)), ("Replaced by", page.replaced_by), ("Still governs", page.still)]
    return " | ".join(f"{k}: {v}" for k, v in pairs if v)


def says_example(page: Page) -> bool:
    return bool(re.search(r"(?i)\b(?:examples?|for instance|e\.g\.|beispiel)\b", page.body))


def reference(page: Page) -> str:
    """A short mark of text and dates. The question to the owner carries it, so that the answer belongs to one text."""
    return digest(f"{page.digest} {terms(page)}")[:8]


def lasts(page: Page) -> str:
    """From when until when, for the person who confirms. A page whose end was not read would say here that it has none."""
    return f"In effect {f'from {page.start}' if page.start else 'at once'}, {f'until {page.until}' if page.until else 'without an end'}."


def with_terms(page: Page, line: str) -> Page:
    """The page as if its header still said what is in that line."""
    said = dict(_pairs(line)[0])
    return replace(page, status=said.get("status", "") or (page.status if page.status in IN_EFFECT or not page.status else "approved"), start=said.get("start", ""), until=said.get("until", ""),
                   replaces=_idents(said.get("replaces", "")), replaced_by=said.get("replaced_by", ""), still=said.get("still", ""))


def write(page: Page) -> str:
    """The text of a page file."""
    status = [("Type", page.kind), ("Status", page.status), ("Function", page.function), ("Owner", page.owner)]
    head = " | ".join([f"{k}: {v}" for k, v in status if v] + [x for x in terms(page).split(" | ") if x and not x.startswith("Status: ")] + [f"{k}: {v}" for k, v in (("Review by", page.review), ("In doubt since", page.doubt)) if v])
    name = f"{page.id}: {page.title}" if (m := HEADING.match(f"# {page.id}: {page.title}")) and m[1] == page.id else page.title      # a wiki title keeps its form
    return f"# {name}\n\n" + (f"{head}\n\n" if head else "") + page.body + "\n"


def is_page(name: Path) -> bool:
    """True for a file in the page folder that holds a page. `name` is relative to that folder."""
    return name.suffix.lower() in (".md", ".txt") and name.stem.lower() not in ("readme", "agents", "claude") and not any(x.startswith(".") for x in name.parts)


def collect(folder: Path, names: Iterable[Path], read: Callable[[Path], bytes | None]) -> tuple[dict[str, Page], list[str]]:
    """The pages among these files by id, and a list of problems worth telling the user about."""
    pages: dict[str, Page] = {}
    problems: list[str] = []
    for name in sorted(filter(is_page, names), key=lambda n: (len(n.parts), n)):               # an old copy in a subfolder does not win over the page
        data = read(name)
        if data is None:
            continue
        try:
            page = parse(data.decode("utf-8"), folder / name)
        except UnicodeDecodeError:
            problems.append(f"{name}: not UTF-8 text, skipped")
            continue
        if page.id in pages:
            problems.append(f"{name}: id {page.id} is already used by {pages[page.id].path.relative_to(folder)}, skipped")
            continue
        pages[page.id] = page
    return pages, problems


def load(folder: Path) -> tuple[dict[str, Page], list[str]]:
    """All pages of a folder."""
    files = [f for f in folder.rglob("*") if f.is_file()]
    away = {f for f in files if f.is_symlink() and not f.resolve().is_relative_to(folder.resolve())}
    pages, problems = collect(folder, (f.relative_to(folder) for f in files if f not in away), lambda name: (folder / name).read_bytes())
    return pages, problems + [f"{f.relative_to(folder)}: a symbolic link to a file outside the page folder, skipped" for f in sorted(away) if is_page(f.relative_to(folder))]


@dataclass(frozen=True)
class Standing:
    """What a page is worth today: 'in effect', 'old cases only', 'ended', 'not approved', 'not yet' or 'unlabelled'."""
    word: str
    detail: str = ""

    @property
    def binding(self) -> bool:
        return self.word in ("in effect", "old cases only")

    def __str__(self) -> str:
        return f"{self.word} ({self.detail})" if self.detail else self.word


def resolver(pages: dict[str, Page]) -> Callable[[str], str]:
    """A function that finds the page meant by 'RET-1200', '0007' or '0007-use-one-queue'."""
    by_name = {p.path.stem: p.id for p in pages.values()}
    return lambda ref: ref if ref in pages else by_name.get(ref) or (f"ADR-{ref}" if f"ADR-{ref}" in pages else ref)


def successors(pages: dict[str, Page]) -> dict[str, list[Page]]:
    """For every id the pages that replace it, whichever of the two pages says so."""
    resolve = resolver(pages)
    out: dict[str, list[Page]] = {}
    for page in pages.values():
        for old in dict.fromkeys(map(resolve, page.replaces)):
            if old != page.id:                                                                 # 'Replaces: RET-1200 (text of 2025)' on RET-1200 itself ends nothing
                out.setdefault(old, []).append(page)
        if page.replaced_by and resolve(page.replaced_by) != page.id:                          # without a page of its own the successor is taken at its word
            out.setdefault(page.id, []).append(pages.get(resolve(page.replaced_by)) or Page(page.replaced_by, "", page.path, "", status="approved"))
    return out


def standing(page: Page, replaced: dict[str, list[Page]], today: str | None = None, vouched: frozenset[str] = frozenset()) -> Standing:
    """What this page is worth on that day. `replaced` comes from successors(); `vouched` are pages that a person confirmed."""
    today = today or dt.date.today().isoformat()
    ended = lambda why: Standing("old cases only" if page.still else "ended", why)
    for other in replaced.get(page.id, []):                                                    # a draft or a rule of next month replaces nothing yet
        took_effect = other.status in IN_EFFECT | ENDED or (not other.status and other.id in vouched)
        if took_effect and (not other.start or other.start <= today):
            if page.still and other.start and other.start <= page.until < today:                               # an end after the successor's start is the end of the old cases
                return Standing("ended", f"replaced by {other.id}, old cases until {page.until}")
            return ended(f"replaced by {other.id}")
    if page.status in ENDED:
        return ended(f"until {page.until}" if page.until else f"marked {page.status}")
    if page.until and page.until < today:
        return ended(f"until {page.until}")
    if page.status in NOT_APPROVED:
        return Standing("not approved", page.status)
    if page.start and page.start > today:
        return Standing("not yet", f"from {page.start}")
    if page.status in IN_EFFECT:
        return Standing("in effect")
    return Standing("unlabelled", "the page does not say whether it is approved")
