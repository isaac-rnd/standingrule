"""Confluence's page format and Jira's text format to Markdown, and what must not travel along: a status that counts, and contact data.

On a rule page the line 'Status: approved' counts. A page that a machine fetched must not say so, whoever wrote it at the source: the line gets
another name here. That is why this program writes Markdown itself instead of handing the raw page over. 'Draft' and 'superseded' stay as they are.
"""
from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone

from standingrule_connect.markup import Reader
from standingrule_connect.web import one_line

# Labels in a wiki's property table that `import` understands in the first lines of a page.
PROPERTIES = {"status", "state", "owner", "decided by", "deciders", "type", "in effect from", "effective from", "valid from", "until", "in effect until", "effective to",
              "valid until", "valid to", "replaces", "supersedes", "replaced by", "superseded by", "still governs", "review by", "function", "business function", "in doubt since"}
IN_FORCE = re.compile(r"(?i)[\W_]*(?:approved|accepted|active|final|in effect|published|valid)")
NOT_IN_FORCE = re.compile(r"(?i)\W*\b(?:superseded|deprecated|retired|withdrawn|obsolete|ended|expired|archived|replaced|draft|proposal|proposed|in review|review|rejected|open|pending)\b")
ELSEWHERE = " at the source"                # 'Status at the source: approved' is text to `import`, not a status

TAGS = {"p": "paragraph", "div": "paragraph", "ul": "bulletList", "ol": "orderedList", "li": "listItem", "table": "table", "tr": "tableRow", "td": "tableCell", "th": "tableCell",
        "blockquote": "paragraph", "pre": "codeBlock", "ac:plain-text-body": "codeBlock", "ac:task-list": "bulletList", "ac:task": "listItem", "ac:task-status": "done", "ac:link": "link",
        "ac:structured-macro": "macro", "ac:macro": "macro", "ac:parameter": "parameter", "del": "~~", "s": "~~", "strike": "~~", "code": "`", "sup": "^", "a": "link",
        "ac:task-id": "unseen", "ac:task-uuid": "unseen", "ac:placeholder": "unseen", "ac:adf-attribute": "unseen", "ac:adf-fallback": "unseen", "script": "script", "style": "unseen"}
SINGLE = {"br": "hardBreak", "time": "date", "ri:user": "mention", "ri:page": "target", "ac:emoticon": "emoji", "img": "picture", "ac:image": "picture", "iframe": "embedded page"}
OPAQUE = {"picture", "embedded page"}        # shown by the wiki, impossible in text
MACROS = {"status", "code", "noformat", "info", "note", "tip", "warning", "panel", "expand", "details", "excerpt", "section", "column", "toc", "anchor"}      # their content is on the page as text
BLOCKS = {"paragraph", "heading", "bulletList", "orderedList", "listItem", "table", "tableRow", "codeBlock", "macro", "doc"}


class _Tree(Reader):
    """Storage format as the same kind of tree that Jira sends, so that one renderer serves both."""

    def __init__(self) -> None:
        self.open: list[tuple[str, dict]] = [("", {"type": "doc", "content": []})]

    def _add(self, node: dict) -> None:
        self.open[-1][1].setdefault("content", []).append(node)

    def handle_starttag(self, tag, attrs):
        named = {k: v or "" for k, v in attrs}
        kind = "heading" if re.fullmatch(r"h[1-6]", tag) else TAGS.get(tag) or SINGLE.get(tag)
        if kind:
            self._add(node := {"type": kind, "attrs": {**named, "level": tag[1:], "name": named.get("ac:name", "")}})
            if tag not in SINGLE:
                self.open.append((tag, node))

    def handle_endtag(self, tag):
        depth = next((i for i in range(len(self.open) - 1, 0, -1) if self.open[i][0] == tag), 0)
        if depth:
            del self.open[depth:]

    def handle_data(self, data):
        above = self.open[-1][1]
        before = above.get("content") or [{"type": "doc"}]
        if above["type"] == "codeBlock":
            self._add({"type": "text", "text": data})
        elif data.strip() or above["type"] not in BLOCKS or before[-1]["type"] not in BLOCKS:       # a line break between two paragraphs is no text
            self._add({"type": "text", "text": re.sub(r"\s+", " ", data)})

    def handle_cdata(self, data):
        self.handle_data(data)

    def handle_comment(self, data):
        self._add({"type": "hidden comment"})


class _Render:
    def __init__(self) -> None:
        self.lost: Counter[str] = Counter()                 # what the page shows and the text does not
        self.properties: list[str] = []                     # 'Owner: Billing' from tables of two columns
        self.labels: list[str] = []                         # the coloured labels: APPROVED, DRAFT
        self.depth = 0                                      # of lists in lists

    def all(self, n: dict) -> str:
        return "".join(self.node(x) for x in n.get("content") or [])

    def node(self, n: dict) -> str:
        kind, at = n["type"], n.get("attrs") or {}
        match kind:
            case "text":
                return self._marked(n)
            case "doc" | "tableCell" | "tableHeader" | "layoutSection" | "layoutColumn" | "mediaSingle" | "mediaGroup":
                return self.all(n)
            case "paragraph" | "panel" | "blockquote" | "caption" | "rule" | "listItem" | "taskItem" | "decisionItem" | "tableRow":
                return f"\n\n{self.all(n).strip()}\n\n"
            case "heading":
                return f"\n\n{'#' * min(int(at.get('level') or 1), 6)} {flat(self.all(n))}\n\n"
            case "codeBlock":
                code = "".join(x.get("text", "") for x in n.get("content") or []).strip("\n")
                fence = "`" * max([3, *(len(x) + 1 for x in re.findall(r"`+", code))])
                return f"\n\n{fence}\n{code}\n{fence}\n\n"
            case "bulletList" | "orderedList" | "taskList" | "decisionList":
                return self._list(n, int(at.get("order") or 1) if kind == "orderedList" else 0)
            case "table":
                return self._table(n)
            case "hardBreak":
                return "\n"
            case "~~" | "`" | "^":
                inner = self.all(n).replace("&lt;", "<") if kind == "`" and "`" not in self.all(n) else self.all(n)
                return f"^{inner}" if kind == "^" else f"{kind}{inner}{kind}" if inner.strip() and (kind != "`" or "`" not in inner) else inner
            case "macro" | "extension" | "bodiedExtension" | "inlineExtension":
                name = at.get("name") or at.get("extensionKey") or "?"
                self.lost[f"macro '{one_line(name, 40)}'"] += name not in MACROS
                if name != "status":
                    return f"\n\n{self.all(n)}\n\n"
                self.labels.append(flat(text := self.all(n)))
                return text.strip()
            case "parameter":
                return f"{self.all(n)}\n\n" if at.get("name") == "title" else ""
            case "status":
                self.labels.append(flat(str(at.get("text", ""))))
                return escape(str(at.get("text", "")))
            case "done":                                                    # Confluence keeps the tick of a task as a word in front of its text
                return "[x] " if self.all(n).strip() == "complete" else "[ ] "
            case "date":
                return at["datetime"] if "datetime" in at else datetime.fromtimestamp(int(at["timestamp"]) / 1000, timezone.utc).date().isoformat()
            case "mention":
                self.lost["name of a person"] += 1
                return "@person"
            case "emoji":
                return str(at.get("text") or at.get("ac:emoji-fallback") or f"({at.get('shortName') or at.get('name') or '?'})")
            case "link":
                text = self.all(n) or "".join(escape(x["attrs"].get("ri:content-title", "")) for x in n.get("content") or [] if x["type"] == "target")
                return text + _to(at.get("href", ""), text)
            case "inlineCard" | "blockCard" | "embedCard":
                return escape(str(at.get("url") or "(link)"))
            case "expand" | "nestedExpand":
                return f"\n\n{escape(str(at.get('title') or ''))}\n\n{self.all(n)}\n\n"
            case "target" | "unseen":
                return ""
        self.lost[{"media": "picture", "mediaInline": "picture"}.get(kind, one_line(kind, 40))] += 1             # a kind nobody has thought of here is named in the report
        return "" if kind in OPAQUE | {"script"} else self.all(n)

    def _marked(self, n: dict) -> str:
        marks = {m["type"]: m.get("attrs") or {} for m in n.get("marks") or []}
        text = f"`{n['text']}`" if "code" in marks and "`" not in n["text"] else escape(n["text"])
        return (f"~~{text}~~" if "strike" in marks else text) + _to(str(marks.get("link", {}).get("href", "")), text)

    def _list(self, n: dict, number: int) -> str:
        lines = []
        self.depth += 1
        for x in n.get("content") or []:
            inner = self.node(x).strip()
            if self.depth < 10:                             # nobody needs more, and a hostile page would cost hours
                inner = re.sub(r"\n{2,}", "\n", inner).replace("\n", "\n  ")
            tick = "[x] " if (x.get("attrs") or {}).get("state") == "DONE" else "[ ] " if x["type"] == "taskItem" else ""
            lines.append(f"  {inner}" if x["type"].endswith("List") else f"{number + len(lines)}. {inner}" if number else f"- {tick}{inner}")
        self.depth -= 1
        return "\n\n" + "\n".join(lines) + "\n\n"

    def _table(self, n: dict) -> str:
        rows = [[self._cell(c) for c in (r.get("content") or [] if r["type"] == "tableRow" else [r])] for r in n.get("content") or []]
        width = max((len(r) for r in rows), default=0)
        kept = []
        for r in rows:
            if width == len(r) == 2 and r[0].strip(" :").lower() in PROPERTIES and 0 < len(r[1]) < 150:
                self.properties.append(f"{r[0].strip(' :')}: {r[1]}".replace("|", "/"))
            elif any(r):
                kept.append("| " + " | ".join(x.replace("|", "\\|") for x in r) + " |")
        return "\n\n" + "\n".join([*kept[:1], "|" + " --- |" * width, *kept[1:]]) + "\n\n" if kept else "\n\n"

    def _cell(self, c: dict) -> str:
        self.lost["joined table cell, check the table"] += any(str((c.get("attrs") or {}).get(x) or 1) != "1" for x in ("colspan", "rowspan"))
        return flat(self.node(c))


def flat(text: str) -> str:
    return " ".join(text.split())


def escape(text: str) -> str:
    """What looks like HTML would vanish from the rendered page, and an agent would still read it."""
    return re.sub(r"<(?=[A-Za-z!/?])", "&lt;", text)


def _to(href: str, text: str) -> str:
    return f" ({escape(flat(href))})" if re.match(r"(?i)(https?|mailto|tel):", href) and href not in text else ""


def _finish(tree: dict) -> tuple[str, str, list[str]]:
    r = _Render()
    text = r.all(tree)
    text = "\n\n".join(x for x in (" | ".join(r.properties), text) if x)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(x.rstrip() for x in text.split("\n"))).strip()
    return text, ", ".join(f"{n} x {what}" for what, n in sorted(r.lost.items()) if n), r.labels


def storage(value: str) -> tuple[str, str, list[str]]:
    """A Confluence page: its text, what is not in it ('2 x picture'), and its coloured labels."""
    p = _Tree()
    p.feed(value)
    return _finish(p.open[0][1])


def adf(value: dict | None) -> tuple[str, str, list[str]]:
    """The same for the description of a Jira issue."""
    return _finish(value or {"type": "doc"})


def without_status(text: str) -> tuple[str, list[str]]:
    """The page with 'Status at the source: approved' in place of 'Status: approved', and what it says about its status. Nothing is taken out of the page."""
    text = "".join(c for c in text.replace("\r\n", "\n").replace("\r", "\n") if c in "\n\t" or unicodedata.category(c) != "Cc").lstrip("\ufeff")
    said: list[str] = []

    def field(piece: str) -> str:
        bits = piece.split(":")                                             # 'Title: Status: approved' as well
        for i, (key, value) in enumerate(zip(bits, bits[1:])):
            word = re.sub(r"[*_`#>\"'\\-]", "", key).strip().lower()
            ended = NOT_IN_FORCE.match(value)
            if word == "status" and "#" not in key or word in ("status", "state") and (ended or IN_FORCE.match(value)):              # but not 'State: Bavaria'
                said.append(one_line(":".join(bits[i + 1:i + 9]).strip(" *_`\"'")))
                bits[i] = key if ended else key.rstrip() + ELSEWHERE
        return ":".join(bits)

    def section(m: re.Match) -> str:
        first = text[m.end():m.end() + 400].strip().split("\n")[0]
        said.append(one_line(first.strip(" *_`")))
        return m[0] if NOT_IN_FORCE.match(first) else m[1] + ELSEWHERE + m[2]

    lines, fence = text.split("\n"), False
    header = 60 if lines[0].strip() == "---" else 0                         # the block between two '---' is read as fields, whatever stands in it
    for i, line in enumerate(lines):
        mark = i >= header and re.match(r"\s{0,3}(```|~~~)", line)
        if not fence:
            lines[i] = "|".join(map(field, line.split("|")))
        if mark and (fence or ":" not in line):
            fence = not fence
    text = "\n".join(lines)
    text = re.sub(r"(?mi)((?:^|\|)[^\S\n]*#+\s*status)([^\S\n]*)$", section, text)
    return text, [x for x in dict.fromkeys(said) if x]


DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b\d{4}-\d\d-\d\d\b")
GAP = r"[ \t\u00a0()./-]"
CONTACT = re.compile(r"[\w.+-]@(?:[\w-]+\.)+[^\W\d_]{2,}|\w[ \t]?[(\[]at[)\]][ \t]?\w"
                     rf"|(?<![\w.,/-])(?:\+\d{{1,3}}{GAP}{{0,4}}|\(?0\d{{1,4}}\)?[ \t\u00a0/-]{{1,3}}|\(\d{{3}}\)[ \t]?|\d{{3}}-(?=\d{{3}}-\d{{4}}))(?:\d{GAP}{{0,4}}){{5,12}}|(?<![\w.,/-])0[1-9]\d{{7,11}}(?!\w)")


def has_contact(text: str) -> bool:
    """An e-mail address or something like a phone number. Names of people in running text are not found."""
    text = unicodedata.normalize("NFKC", html.unescape(text))
    return bool(CONTACT.search(DATE.sub(" ", re.sub("[\u00ad\u200b-\u200f\u2060\ufeff]", "", text))))


def without_contact(text: str) -> str:
    """For titles in the report: a page is held back by its name, never with the address that was found."""
    return "(title left out: it holds an address or a number)" if has_contact(text) else text
