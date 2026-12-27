"""`standingrule import`: turn an export into rule pages. Reads files you already have; there are no connectors and no credentials."""
from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from standingrule import pages as P
from standingrule import text as T
from standingrule.markup import Reader

SKIP = {"script", "style", "nav", "footer", "svg"}
LOST = {"img": "picture", "ac:image": "picture", "iframe": "embedded page", "video": "video", "audio": "sound", "object": "embedded file", "embed": "embedded file", "canvas": "drawing", "input": "form field"}
BREAK = {"p", "div", "br", "li", "tr", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "section"}


class _Text(Reader):
    def __init__(self) -> None:
        self.out: list[str] = []
        self.title = ""
        self._in_title = False
        self._skip = 0
        self._parameter = False                                                                # the value of a setting inside a Confluence macro, such as its colour
        self.lost: Counter[str] = Counter()                                                    # what the page shows and the text does not

    def handle_startendtag(self, tag, attrs):
        if tag == "time" and not self._skip:                                                   # Confluence stores a date without a text
            self.out.append(f" {dict(attrs).get('datetime') or ''} ")
        else:
            super().handle_startendtag(tag, attrs)

    def handle_cdata(self, data):
        if not self._skip:                                                                     # the code block of a Confluence page
            self.out.append("\n```\n" + data.strip("\n") + "\n```\n")

    def handle_starttag(self, tag, attrs):
        named = dict(attrs)
        if not self._skip:
            if tag in LOST:
                self.lost[LOST[tag]] += 1
            elif tag == "ri:user":
                self.lost["name of a person"] += 1
                self.out.append(" @person ")
            elif tag in ("ac:structured-macro", "ac:macro") and named.get("ac:name") not in ("status", "code", "info", "note", "tip", "warning", "panel", "expand", "noformat"):
                self.lost[f"macro `{named.get('ac:name') or '?'}`"] += 1
        self._parameter = tag == "ac:parameter" and named.get("ac:name") != "title"
        self._in_title = tag == "title" and not self._skip                                     # drawings have titles too
        self._skip += tag in SKIP
        if tag in BREAK:
            self.out.append("\n" + ("- " if tag == "li" else "#" * int(tag[1]) + " " if re.fullmatch(r"h\d", tag) else ""))
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        self._in_title = self._parameter = False
        self._skip -= tag in SKIP and self._skip > 0
        if tag in BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip and not self._parameter:
            self.out.append(re.sub(r"\s+", " ", data))


def html(text: str) -> tuple[str, str, str]:
    """Title, text, and what of the page is not in the text: '2 x picture, 1 x macro `jira`'."""
    p = _Text()
    p.feed(text)
    body = re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", "".join(p.out))).strip()
    return re.sub(r"\s+", " ", p.title).strip(), body, ", ".join(f"{n} x {what}" for what, n in sorted(p.lost.items()))


def _lift(title: str, body: str) -> str:
    """Wikis keep status and owner in a table of two columns. Rows with a field that standingrule knows become the header; the other rows stay where they are."""
    lines, head = body.split("\n"), []
    if lines and re.fullmatch(r"#+ (.+)", lines[0]) and lines[0].lstrip("# ").strip() == title:                       # the heading of the page once more
        lines = lines[1:]
    for i, line in enumerate(lines):
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) == 2 and line.lstrip().startswith("|") and P.FIELDS.get(cells[0].rstrip(":").lower()) not in (None, "title", "id"):
            head.append(f"{cells[0].rstrip(':')}: {cells[1]}")
            lines[i] = ""
    return "\n\n".join(x for x in (" | ".join(head), re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()) if x)


def without_claim(text: str, path: Path) -> tuple[str, str]:
    """The page without its own word that it is approved, and that word. Whoever may edit a wiki could otherwise put a rule into effect here."""
    said = P.parse(text, path).status
    if said not in P.IN_EFFECT:                                                                # 'draft' and 'superseded' bind nobody
        return text, ""
    page = P.parse(re.sub(r"(?mi)^(#+)\s*status[ \t]*$", r"\1 Status at the source", text), path)
    return P.write(replace(page, status="")), said


def _name(text: str) -> str:
    return re.sub(r"[^\w.-]+", "-", text).strip("-.")[:80] or "page"


NO_PAGES = {"readme", "agents", "claude", "gemini", "skill", "copilot-instructions"}         # files with a meaning of their own. In records/ they would instruct every agent that works there


PLAIN = ("text", "rule", "body", "content")                                                  # columns that hold the rule itself and need no heading
KNOWN = P.IN_EFFECT | P.ENDED | P.NOT_APPROVED                                               # a tracker also has a status, `Done` for instance, that says nothing about a rule


def _some(names: list[str]) -> str:
    return ", ".join(T.clean(x, 60) for x in names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")


def convert(source: Path) -> tuple[dict[str, str], list[str]]:
    """File name and content of each page, and what was left out or renamed.

    HTML and Markdown: one page per file. CSV: one page per row; needs a key and a summary or title column, takes over text, owner and dates, and names the other columns.
    `import` takes away what a page says about being approved: here a rule binds because a person confirmed it.
    """
    if not source.exists():
        raise ValueError(f"no such file or folder: {source}")
    csv.field_size_limit(100_000_000)
    out: dict[str, str] = {}
    left: list[str] = []

    def add(ident: str, content: str, origin: str) -> None:
        if ident.lower() in NO_PAGES:
            left.append(f"{origin}: {ident} is not read as a rule page; rename the file if it is one")
            return
        name, n = ident, 2
        while f"{name}.md" in out:
            name, n = f"{ident}-{n}", n + 1
        if name != ident:
            left.append(f"{origin}: another page is called {ident} already, saved as {name}")
            content = content.replace(f"# {ident}:", f"# {name}:", 1)
        out[f"{name}.md"] = content

    for f in sorted(source.rglob("*")) if source.is_dir() else [source]:
        if not f.is_file():
            continue
        kind = f.suffix.lower()
        try:
            text = f.read_text(encoding="utf-8-sig") if kind in (".html", ".htm", ".md", ".txt", ".csv") else ""
        except UnicodeDecodeError:
            left.append(f"{f.name}: not UTF-8")
            continue
        if kind in (".html", ".htm"):
            title, body, lost = html(text)
            if not body:
                left.append(f"{f.name}: no text found")
                continue
            number = re.search(r"(\d{6,})$", f.stem)       # wiki exports end the file name with the page number
            ident = f"PAGE-{number[1]}" if number else _name(f.stem)
            head = f"{ident}: {title or f.stem}" if number else title or f.stem      # without a number the file name is the id
            add(ident, f"# {head}\n\n{_lift(title, body)}\n", f.name)
            if lost:
                left.append(f"{f.name}: taken over without {T.clean(lost, 300)}")
        elif kind in (".md", ".txt"):
            add(_name(f.stem), text, f.name)
        elif kind == ".csv":
            first = text.split("\n", 1)[0]
            mark = max(",;\t", key=lambda c: len(next(csv.reader([first], delimiter=c), [])))       # spreadsheets write semicolons in many countries
            rows = list(csv.DictReader(io.StringIO(text, newline=""), delimiter=mark))
            low = {k.lower().strip(): k for k in (rows[0] if rows else {}) if k}
            key = next((low[k] for k in ("issue key", "key", "id", "number") if k in low), None)
            head = next((low[k] for k in ("summary", "title", "subject", "name") if k in low), None)
            if not key or not head:
                left.append(f"{f.name}: needs a column `Key` or `ID` and one `Title` or `Summary`; it has {_some(list(low.values()))}")
                continue
            texts = [low[k] for k in (*PLAIN, "description", "resolution", "decision") if k in low]
            fields = {k: c for k, c in low.items() if P.FIELDS.get(k) not in (None, "title", "id", "kind") and c not in (key, head)}
            if unused := [c for c in low.values() if c not in (key, head, *texts, *(c for k, c in fields.items() if P.FIELDS[k] != "status")) and any(isinstance(r[c], str) and r[c].strip() for r in rows)]:
                left.append(f"{f.name}: columns that were not taken over: {_some(unused)}")
            for i, r in enumerate(rows, 2):
                if not (r[key] or "").strip():
                    left.append(f"{f.name}, row {i}: no key")
                    continue
                ident = _name(r[key])
                says = [f"{k.capitalize()}: {' '.join(r[c].replace('|', '/').split())}" for k, c in fields.items() if (r[c] or "").strip() and (P.FIELDS[k] != "status" or r[c].strip().lower() in KNOWN)]
                rest = "\n\n".join(r[k].strip() if k.lower().strip() in PLAIN else f"## {k}\n\n{r[k].strip()}" for k in texts if (r[k] or "").strip())
                if not rest:
                    left.append(f"{f.name}, row {i}: {ident} has a title and no text")
                add(ident, "\n\n".join(x for x in (f"# {ident}: {r[head] or ''}", " | ".join(says), rest) if x) + "\n", f"{f.name}, row {i}")
        else:
            left.append(f"{f.name}: format not supported")
    return out, left
