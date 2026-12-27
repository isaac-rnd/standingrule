"""Show names and texts from a repository without letting them speak for standingrule.

File names, keys, owners and titles come from whoever can open a pull request. In a table, a build log or a file for agents they must
not hide something, look like a line of standingrule itself, or carry a sentence.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

HIDDEN = re.compile("[\u202a-\u202e\u2066-\u2069\ufff9-\ufffb\U000e0000-\U000e007f]")      # change the reading order, or cannot be seen at all


def clean(s: object, limit: int = 300) -> str:
    """One line without control characters and without characters that nobody can see."""
    text = "".join(c if c.isprintable() else " " if c.isspace() else "" if unicodedata.category(c) == "Cf" else "\ufffd" for c in str(s))
    return text if len(text) <= limit else text[:limit] + "..."


def code(s: object) -> str:
    """A name in a Markdown code span, also inside a table."""
    return "`" + clean(s).replace("`", "'").replace("|", "\\|") + "`"


def plain(s: object, limit: int = 300) -> str:
    """Text in a Markdown table that stays text."""
    return re.sub(r"([\\`*\[\]|])", r"\\\1", clean(s, limit).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def path(s: str) -> str:
    """A file name in Markdown. Ordinary ones stay as they are, all others go into a code span."""
    return s if re.fullmatch(r"[A-Za-z0-9./+_#-]+", s) and not re.search(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])|^www", s) else code(s)


def link(name: str, path: str) -> str:
    return f"[{plain(name)}]({quote(path.encode('utf-8', 'surrogateescape'), safe='/')})"


def ordinary(name: str, other: str) -> str:
    """The name if it looks like one, else `other`. A name with spaces could be a sentence for an agent."""
    return name if re.fullmatch(r"[\w./@+()\[\]~$=:-]{1,300}", name) and name.isprintable() else other


def hidden(text: str) -> str:
    """'U+202E, U+E0041' for characters that a reader of the page cannot see but an agent can."""
    return ", ".join(sorted({f"U+{ord(c):04X}" for c in HIDDEN.findall(text)})[:5])


def unrendered(text: str) -> list[str]:
    """Pieces of a Markdown page that its readers do not see and coding agents do: comments, unused link definitions, long tooltips, hidden HTML."""
    text = re.sub(r"(?ms)^ {0,3}(```|~~~).*?(^ {0,3}\1[^\n]*$|\Z)|(`+)(?!`)[^\n]*?(?<!`)\3(?!`)", " ", text)           # code is shown as it is
    out = re.findall(r"(?s)<!--.*?(?:-->|\Z)", text)
    for whole, label, title in re.findall(r"(?m)^( {0,3}\[([^\]\n]{1,200})\]:[ \t]*\S+[ \t]*(.*))$", text):
        if len(title) > 60 or text.lower().count(f"[{label.lower()}]") < 2:
            out.append(whole)
    out += [m[0] for m in re.finditer(r"!\[([^\]\n]{61,})\]|\]\([^()\n]*[\"'][^\n\"']{61,}[\"']\)", text)]
    out += re.findall(r"(?i)<(?:script|style|template|noscript|title|svg|iframe)\b[^\n]{0,300}|<\w+\s[^>\n]{0,300}?\b(?:hidden|aria-label|title|alt|style)\b[^\n]{0,300}", text)
    return [clean(" ".join(x.split()), 80) for x in out]


def count(n: int, thing: str) -> str:
    return f"{n} {thing}{'' if n == 1 else 's'}"


def inside(root: Path, path: Path) -> Path:
    """The path, if writing there stays inside the repository."""
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{clean(path.relative_to(root).as_posix())} leads out of the repository through a symbolic link; nothing written there")
    return path
