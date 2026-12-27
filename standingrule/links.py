"""Find the links between code and rule pages.

A link is a comment beside the code, `rule: RET-2101`. Files that cannot hold comments, such as JSON, are linked by a line
in `rules.map`:  config/fees.json#return_fee  RET-2101

`rule: RET-2101@2` says that somebody compared the code with version 2 of the rule. Without a number it only says where the rule applies.
"""
from __future__ import annotations

import ast
import json
import posixpath
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

MAP = "rules.map"
LOCK = "rules.lock"
LARGEST = 2_000_000                  # bytes; larger files are counted as not searched
VENDORED = "tools/standingrule.pyz"            # the copy that `standingrule init` puts into a repository
SCRIPT = "tools/standingrule-check.sh"         # what a build server runs
GENERATED = (".claude/rules/business-rules/", ".github/instructions/business-rules/", ".agents/business-rules/")
NOT_CODE = {".md", ".rst", ".txt", ".lock", ".map", ".svg", ".pdf"}
ID = r"\w[\w.]*(?:-\w[\w.]*)*"
REF = rf"{ID}(?:@\d{{1,6}}(?!\d))?"
REFS = rf"{REF}(?:\s*,\s*{REF})*"                   # RET-2101, or several: RET-2101@2, PRI-0310
TAG = re.compile(rf"(?:#|//|--|/\*|\*|<!--|;|%|\"\"\"|''')\s*rules?:\s*({REFS})(.*)", re.I)
LOOSE = re.compile(rf"(?:#|//|--|/\*|\*|<!--|;|%)[ \t]*rules?[ \t]+({REF})[ \t]*(?:\*/|-->)?[ \t]*$", re.I | re.M)      # the colon was forgotten
ENTRY = re.compile(rf"(.+?)\s+({REFS})")                                 # a line of rules.map; the path may contain spaces, the ids may not
TEST = re.compile(r"(^|/)(tests?|__tests__|e2e)/|(^|/)(test_[^/]*|conftest\.py)$|[._-]test\.\w+$|[._-]spec\.([cm]?[jt]sx?|rb)$|_spec\.rb$|[a-z0-9]Tests?\.\w+$")
REMARK = re.compile(r"\s*(#(?!\[|!|define\b|include\b|if|e|pragma\b)|//|--|/?\*|<!--|-->|;|%)|\s*$")      # an empty line, or nothing but a comment
# Good enough to name the place in languages without a parser here; the line number is what counts.
DEFINITION = re.compile(
    r"^\s*(?!(?:return|new|throw|else|await|yield|if|for|while|switch|case|and|or|not)\b)(?:export\s+|default\s+|public\s+|private\s+|protected\s+|internal\s+|static\s+|async\s+|final\s+|override\s+|abstract\s+)*"
    r"(?:(?:function|func|fun|fn|def|class|interface|struct|enum|trait|type|const|let|var|val|sub)\s+(?:\([^)]*\)\s*)?([A-Za-z_$][\w$]*)"
    r"|create\s+(?:or\s+replace\s+)?(?:view|table|function|procedure|trigger)\s+([\w.\"]+)"
    r"|(?:[\w<>\[\],.?]+\s+)+([A-Za-z_$][\w$]*)\s*\([^;]*$)", re.I)


@dataclass(frozen=True)
class Link:
    rule: str
    path: str            # relative to the repository, with forward slashes
    line: int            # 0 when the link comes from rules.map
    name: str            # function, class, table or key; may be empty
    version: int = 0     # the version of the rule that somebody compared this code with; 0 when the link does not say

    @property
    def place(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


@dataclass
class Scan:
    """What a search of the repository found."""
    links: list[Link] = field(default_factory=list)
    map_problems: list[str] = field(default_factory=list)                  # lines of rules.map that lead nowhere
    unread: list[tuple[str, int, str, str]] = field(default_factory=list)  # path, line and name of comments that look like a link but are none, and the page that may be meant
    skipped: list[str] = field(default_factory=list)                       # files too large to search


def files(root: Path, pages_dir: str) -> list[str]:
    """Files that may hold links: what Git knows, or everything when this is not a Git repository."""
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"], check=True, capture_output=True).stdout
        names = [n for n in out.decode("utf-8", "surrogateescape").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]
    skip = (pages_dir.rstrip("/") + "/", *GENERATED)
    return sorted({n for n in names if not n.startswith(skip) and Path(n).suffix.lower() not in NOT_CODE and Path(n).name not in (MAP, LOCK)})


def read(path: Path) -> str | None:
    """The text, or None for binary and very large files. Old encodings do not matter: links are plain ASCII."""
    try:
        if not path.is_file() or path.stat().st_size > LARGEST:                                # a device has no size and no end
            return None
        data = path.read_bytes()
    except OSError:
        return None
    return decode(data)


def decode(data: bytes) -> str | None:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace").replace("\r\n", "\n")
    if b"\0" in data[:8000]:
        return None
    try:
        return data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return data.decode("latin-1").replace("\r\n", "\n")


def functions(text: str) -> list[tuple[int, int, str]]:
    """(first line, last line, qualified name) of every Python function and class; decorators count as part of it."""
    try:
        todo: list[tuple[ast.AST, str]] = [(ast.parse(text), "")]
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    out: list[tuple[int, int, str]] = []
    while todo:                                                                                # no recursion: generated code can be nested a thousand times
        node, prefix = todo.pop()
        for child in (c for part in ("body", "orelse", "finalbody", "handlers", "cases") for c in getattr(node, part, ())):   # only statements hold definitions
            name = ""
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + child.name
                out.append((min([child.lineno, *(d.lineno for d in child.decorator_list)]), child.end_lineno or child.lineno, name))
            todo.append((child, name + "." if name else prefix))
    return sorted(out, key=lambda d: (d[0], -d[1]))


def code_below(lines: list[str], n: int) -> int:
    """First line of code after the comment on line n, past empty lines and further comments; 0 if none follows soon."""
    until = ""                                                                                 # what ends the long comment we are in
    for i in range(max(1, n - 60), min(len(lines), n + 200) + 1):
        line = lines[i - 1]
        if not until:
            m = re.match(r"\s*(/\*|<!--)", line)
            until = {"/*": "*/", "<!--": "-->"}[m[1]] if m else ""
            if i > n and not m and not REMARK.match(line) and not TAG.search(line):
                return i
            line = line[m.end():] if m else line
        if until and until in line:
            until = ""
    return 0


C_LIKE = (".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".m", ".mm")
C_NAME = re.compile(r"[\w\s*&:<>,~]*?(?<![\w~])([A-Za-z_~][\w:~]*)\s*\((?!.*;)")      # `char *name(int a,`; no call, no prototype


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def c_head(lines: list[str], start: int) -> int:
    """In C and its relatives the return type can stand on a line of its own, and `#ifdef` above a function: the line where the function itself begins."""
    head = start
    for _ in range(8):
        below = code_below(lines, head)
        if not below or indent(lines[below - 1]) != indent(lines[start - 1]):
            break
        words, then = lines[head - 1][:300], lines[below - 1][:300]
        if not re.match(r"\s*#\s*(if|pragma\b)", words) and not (re.fullmatch(r"[\w\s*&:<>,]*[\w*&>]\s*", words) and re.match(r"[\w\s*&:<>,~]*\w\s*(\(|$)", then) and not lines[below - 2].isspace() and lines[below - 2]):
            break
        head = below
    return head


def defined(line: str) -> str:
    """The name that a line defines, in languages without a parser here."""
    m = DEFINITION.match(line[:300])                                                           # not through minified code
    return next(g for g in m.groups() if g).strip('"') if m else ""


def definitions_above(lines: list[str]):
    """A function that gives the nearest definition at or above a line. It reads every line once, however often it is asked."""
    names = [""]

    def nearest(n: int) -> str:
        for line in lines[len(names) - 1:n]:
            names.append(defined(line) or names[-1])
        return names[n]

    return nearest


def place_name(lines: list[str], n: int, column: int, defs: list[tuple[int, int, str]], nearest, c: bool = False) -> str:
    """Name the code that the comment on line n (counted from 1), starting at this column, speaks about."""
    alone = not lines[n - 1][:column].strip()
    below = code_below(lines, n)
    if alone and below:                                                                       # directly above a function, also inside a class
        for first, _, name in defs:
            if first == below:
                return name
    inside = [d for d in defs if d[0] <= n <= d[1]]
    if inside:
        return max(inside, key=lambda d: d[0])[2]

    target = n if not alone else next((i for i in range(below, min(len(lines), below + 5) + 1) if not lines[i - 1].lstrip().startswith(("@", "#["))), 0) if below else 0
    if c and alone and target and (m := C_NAME.match(lines[c_head(lines, target) - 1][:300])):
        return m[1]
    if target and defined(lines[target - 1]):
        return defined(lines[target - 1])
    if lines[n - 1].startswith((" ", "\t")) and nearest(n - 1):                              # indented: the nearest definition above
        return nearest(n - 1)
    m = re.match(r"\s*(?:-\s+)?[\"']?([\w.-]+)[\"']?\s*[:=]", lines[target - 1][:300]) if target else None      # a setting: `FEE = 4`
    return m[1] if m else ""


def is_test(path: str) -> bool:
    return bool(TEST.search(path))


def references(text: str) -> list[tuple[str, int]]:
    """[("RET-2101", 2), ("PRI-0310", 0)] from "RET-2101@2, PRI-0310"."""
    parts = [r.strip().rstrip(".").partition("@") for r in text.split(",")]
    return [(rule, int(version or 0)) for rule, _, version in parts if rule]


def _bare(rule: str) -> str:
    """PRK105, prk-105 and PRK_105 are the same to a person."""
    return re.sub(r"[\W_]", "", rule).casefold()


def map_entries(text: str) -> list[tuple[int, str, str, list[tuple[str, int]]]]:
    """(line, path, key, references) for every line of rules.map; no references when the line is incomplete."""
    out = []
    for i, line in enumerate(text.split("\n"), 1):
        line = line.split(" # ")[0].strip()
        if line and not line.startswith("#"):
            m = ENTRY.fullmatch(line) if len(line) <= 1000 else None
            path, _, key = (m[1] if m else line).partition("#")
            out.append((i, posixpath.normpath(path.strip()), key, references(m[2]) if m else []))
    return out


def scan(root: Path, pages_dir: str, known: frozenset[str] = frozenset()) -> Scan:
    """Search code and `rules.map` for links. `known` are the ids of all pages.

    `rule: RET-2101` is a link even without a page, so that a typing error is noticed. A name without a digit, such as
    `rule: refund-policy`, is a link only if there is such a page, because comments may also use the words for something else.
    """
    out = Scan()
    alike = {_bare(x): x for x in known}
    for name in files(root, pages_dir):
        if (root / name).is_symlink():                                                        # what it points to is searched under its own name, or is none of our business
            continue
        text = read(root / name)
        if text is None:
            if (root / name).is_file() and (root / name).stat().st_size > LARGEST:
                out.skipped.append(name)
            continue
        if "rule" not in text.lower():
            continue
        out.unread += [(name, text.count("\n", 0, m.start()) + 1, r, r) for m in LOOSE.finditer(text) for r, _ in references(m[1]) if r in known]
        if not re.search(r"rules?:", text, re.I):
            continue
        lines = text.split("\n")
        nearest = definitions_above(lines)
        defs = functions(text) if name.endswith((".py", ".pyi")) else []
        for i, line in enumerate(lines, 1):
            m = TAG.search(line)
            if m:
                refs = references(m[1])
                sure = [(r, v) for r, v in refs if r in known or re.search(r"-.*\d", r)]
                where = place_name(lines, i, m.start(), defs, nearest, name.lower().endswith(C_LIKE)) if sure else ""
                out.links += [Link(r, name, i, where, v) for r, v in sure]
                if not re.search(r"\w", m[2]):                                                  # nothing but the ids: meant as a link
                    out.unread += [(name, i, r, alike.get(_bare(r), "")) for r, v in refs if (r, v) not in sure and ("-" in r or _bare(r) in alike)]

    for i, path, key, refs in map_entries(read(root / MAP) or ""):
        if posixpath.isabs(path) or re.match(r"[A-Za-z]:|\.\.(?:/|$)", path) or not (root / path).resolve().is_relative_to(root.resolve()):
            out.map_problems.append(f"{MAP}:{i}: {path} is not in this repository")
            continue
        text = read(root / path)
        if not refs:
            out.map_problems.append(f"{MAP}:{i}: no rule id after '{path}{'#' + key if key else ''}'")
        elif not (root / path).is_file():
            out.map_problems.append(f"{MAP}:{i}: {path} does not exist")
        elif key and text is not None and value(path, text, key) is MISSING:
            out.map_problems.append(f"{MAP}:{i}: '{key}' is not in {path} any more")
        else:
            out.links += [Link(r, path, 0, key, v) for r, v in refs]
    return out


def commits(root: Path, rule: str, limit: int = 30) -> list[tuple[str, str, list[str]]]:
    """(hash, date, files) of commits whose message names the rule. Free links for teams that already write ids into messages."""
    try:
        exact = "(^|[^[:alnum:]_-])" + rule.replace(".", "[.]") + "([^[:alnum:]_-]|$)"            # RET-21 is not RET-210
        out = subprocess.run(["git", "-C", str(root), "-c", "core.quotePath=false", "log", f"-n{limit}", "--no-merges", "-E", f"--grep={exact}",
                              "--relative", "--name-only", "--format=%x1e%h%x1f%as%x1f"], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.CalledProcessError):                                          # no Git, or no commit yet
        return []
    found = []
    for entry in out.split("\x1e")[1:]:
        short, date, names = entry.split("\x1f", 2)
        found.append((short, date, [n for n in names.split("\n") if n]))
    return found


MISSING = object()


def value(path: str, text: str, key: str) -> object:
    """What a settings file says for 'fees.0.amount', or MISSING. For anything but clean JSON the whole text stands for the value."""
    whole = text if key in text else MISSING
    if not path.endswith(".json"):
        return whole
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):                                                       # JSON with comments, for example
        return whole

    def inside(node: object, rest: str) -> object:
        """A key may itself contain dots."""
        if isinstance(node, list):
            head, _, tail = rest.partition(".")
            if not head.isdigit() or int(head) >= len(node):
                return MISSING
            return inside(node[int(head)], tail) if tail else node[int(head)]
        if not isinstance(node, dict):
            return MISSING
        if rest in node:
            return node[rest]
        return next((v for k in node if rest.startswith(k + ".") and (v := inside(node[k], rest[len(k) + 1:])) is not MISSING), MISSING)

    return inside(data, key)
