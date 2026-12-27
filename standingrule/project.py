"""Everything the commands need to know about one repository: its pages, its links, and what people confirmed.

What a named person confirmed holds until a named person confirms something else. So the dates and the end of a confirmed rule come from
rules.lock and not from its page, and a page that nobody confirmed cannot replace a confirmed one, not even when the confirmed page names it as
its successor. Rules without a confirmation follow their page.
"""
from __future__ import annotations

import datetime as dt
import json
import posixpath
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T

CONFIG = "rules.json"
AGENTS = ("claude", "copilot", "codex", "cursor", "gemini", "antigravity", "junie", "zed")          # names for "agents" in rules.json
VIA = re.compile(r"(mail|chat|call|meeting|ticket|pull-request):(?=[^ ]*\d)[\w.#/-]{1,40}")           # how the owner answered, and a date or number to find it again


@dataclass(frozen=True)
class Confirmation:
    """A named person read this wording and these terms and stands behind using them."""
    digest: str
    date: str
    by: str
    version: int = 1     # goes up when the rule itself changed, not only its wording or its end
    terms: str | None = None                 # as pages.terms() writes them; None in a file written before they were recorded
    same_as: str = ""                        # digest of the text that first had this version number, when only the wording has changed since
    via: str = ""                            # where the answer can be found: "mail:2026-12-20", "ticket:SHOP-12"; empty when nobody noted it

    @property
    def meant(self) -> str:
        """What the version number stands for. Two branches can both make a version 2; this tells them apart."""
        return (self.same_as or self.digest).split("+")[0]                   # the second part belongs to the excerpt of a long page


class Rules:
    """Pages and confirmations, and what follows from them on one day."""

    def __init__(self, pages: dict[str, P.Page], lock: dict[str, Confirmation], today: str, folder: Path):
        self.pages, self.today, self.recorded = pages, today, lock
        self.lock = {r: self._modern(pages.get(r), c) for r, c in lock.items()}
        gone = {r: P.Page(r, "", folder / f"{r}.md", "") for r in self.lock if r not in pages}                         # a deleted page revives nothing
        self.agreed = {r: P.with_terms(g, self.lock[r].terms) if r in self.lock and self.lock[r].terms is not None else g for r, g in {**gone, **pages}.items()}
        self.replaced, self.resolve = P.successors(self.agreed), P.resolver(self.agreed)
        self.waiting: dict[str, list[P.Page]] = {}                           # confirmed rule -> successors that nobody has confirmed
        for old in [r for r in self.replaced if r in self.lock]:             # also when the old page names the successor itself: its start date would be anybody's
            self.waiting[old] = [o for o in self.replaced[old] if not self.signed(o.id)]
            self.replaced[old] = [o for o in self.replaced[old] if self.signed(o.id)]

    @staticmethod
    def _modern(page: P.Page | None, c: Confirmation) -> Confirmation:
        """A line of an earlier version, read as a present one while the page is still the one that was confirmed."""
        if page and c.terms is None and c.digest == page.whole:
            return replace(c, digest=page.digest, terms=P.terms(page))
        if page and c.terms is not None and page.kind in ("", "answer") and c.digest == P.quoted(page.title, page.body):      # the digest had one part for long pages too
            return replace(c, digest=page.digest)
        return c

    def standing(self, rule: str) -> P.Standing:
        state = P.standing(self.agreed[rule], self.replaced, self.today, frozenset(o.id for o in self.replaced.get(rule, []) if self.signed(o.id)))
        if state.word == "unlabelled" and self.signed(rule):                 # an ordinary wiki page: the person who confirmed it vouches
            return P.Standing("in effect", f"confirmed by {T.clean(self.lock[rule].by, 60)}")
        if state.word == "old cases only" and not self.signed(rule):         # keeping a replaced rule alive needs a person as well
            return P.Standing("ended", state.detail)
        return state

    def confirmed(self, rule: str) -> bool:
        """True when a person confirmed exactly what the page says now."""
        c = self.lock.get(rule)
        return bool(c) and rule in self.pages and c.digest == self.pages[rule].digest and c.terms == P.terms(self.pages[rule])

    def signed(self, rule: str) -> bool:
        """True when it is known which terms a person confirmed, even if the page has changed since."""
        return rule in self.lock and self.lock[rule].terms is not None

    def moved(self, rule: str) -> str:
        """How the terms on the page differ from the confirmed ones, for a message; empty when only the text changed."""
        c = self.lock[rule]
        now = P.terms(self.pages[rule])
        return "" if c.terms is None or c.terms == now else f" (confirmed: '{T.clean(c.terms) or 'no dates'}', now: '{now or 'no dates'}')"

    def nowhere(self, rule: str) -> list[str]:
        """What the page says it replaces without a page or a confirmation of that name: often a typing error."""
        return [x for x in self.pages[rule].replaces if self.resolve(x) not in self.agreed]

    def pairs(self) -> set[tuple[str, str]]:
        """(old rule, its successor), confirmed or not."""
        return {(old, o.id) for source in (self.replaced, self.waiting) for old, heirs in source.items() if old in self.pages for o in heirs}


class Project(Rules):
    def __init__(self, root: Path, today: str | None = None):
        self.root = root
        config = _own(root, CONFIG) or "{}"
        self.pages_dir, self.agents = pages_folder(config), agents(config)
        pages, self.page_problems = P.load(root / self.pages_dir)
        self.scan = L.scan(root, self.pages_dir, frozenset(pages))
        self._by_rule: dict[str, list[L.Link]] = {}
        for link in self.scan.links:
            self._by_rule.setdefault(link.rule, []).append(link)
        text = _own(root, L.LOCK)
        self.lock_problems, self.twice = lock_problems(text)
        lock = {r: replace(c, digest="") if r in self.twice else c for r, c in read_lock(text).items()}      # nobody knows which of the two texts holds, so agents get neither
        super().__init__(pages, lock, today or dt.date.today().isoformat(), root / self.pages_dir)

    def with_lock(self, lock: dict[str, Confirmation], pages: dict[str, P.Page] | None = None) -> Rules:
        """The same pages with other confirmations."""
        return Rules(pages or self.pages, lock, self.today, self.root / self.pages_dir)

    def behind(self, link: L.Link) -> bool:
        """True when the rule has a newer confirmed version than the one this code was compared with. A link without a number says nothing about it."""
        return link.rule in self.lock and max(link.version, 1) < self.lock[link.rule].version

    def by_rule(self) -> dict[str, list[L.Link]]:
        return self._by_rule

    def called(self, name: str) -> str:
        """The id that somebody means who writes `ret-2101` or `records/RET-2101.md`."""
        path = name.replace("\\", "/").removeprefix("./")
        found = [r for r, g in self.pages.items() if self.rel(g) == path or r.casefold() == name.casefold()] if name not in self.pages else []
        return found[0] if len(found) == 1 else name

    def rel(self, page: P.Page) -> str:
        return page.path.relative_to(self.root).as_posix()

    @property
    def run(self) -> str:
        return command(self.root)


def command(root: Path) -> str:
    """How standingrule is called in this repository. Messages name the command that works there."""
    return f"{'py' if sys.platform == 'win32' else 'python3'} {L.VENDORED}" if (root / L.VENDORED).exists() else "standingrule"


def _own(root: Path, name: str) -> str:
    """A file of standingrule itself; empty when there is none."""
    f = root / name
    if f.exists() and not f.is_file():
        raise ValueError(f"{name} is not an ordinary file")
    return f.read_text(encoding="utf-8") if f.exists() else ""


def pages_folder(config: str) -> str:
    """The folder that rules.json names."""
    try:
        said = json.loads(config)
        folder = said.get("pages", "records") if isinstance(said, dict) else None
    except (ValueError, RecursionError) as e:
        raise ValueError(f"{CONFIG} is not valid JSON: {e}") from None
    if not isinstance(folder, str) or not folder.strip() or folder.startswith("/") or ".." in folder.replace("\\", "/").split("/"):
        raise ValueError(f'{CONFIG} has to look like {{"pages": "records"}}, with a folder inside the repository')
    return posixpath.normpath(folder)


def agents(config: str) -> list[str]:
    """The coding agents that rules.json names; Claude and Copilot when it names none."""
    said = json.loads(config).get("agents", ["claude", "copilot"])                             # pages_folder() has looked at the rest
    if not isinstance(said, list) or not all(x in AGENTS for x in said if isinstance(x, str)) or not all(isinstance(x, str) for x in said):
        raise ValueError(f'"agents" in {CONFIG} has to be a list with some of these names: {", ".join(AGENTS)}')
    return sorted(set(said), key=AGENTS.index)


def find_root(start: Path) -> Path:
    """The nearest folder above with rules.json or .git, else the starting folder."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / CONFIG).exists() or (folder / ".git").exists():
            return folder
    return start


def _records(text: str) -> list[tuple[str, Confirmation]]:
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):                       # not splitlines(), which also breaks at characters nobody sees
        said, bar, terms = line.partition(" |")
        parts = said.split(None, 3)
        if len(parts) == 4 and not line.startswith("#") and (text := P.WORDING.fullmatch(parts[1])):
            rule, _, version = parts[0].partition("@")
            via, by = re.fullmatch(r"(?:via=(\S+)\s+)?(.*)", parts[3].strip()).groups()
            out.append((rule, Confirmation(text[1], parts[2], by, int(version) if version.isdigit() and len(version) < 7 else 1, terms.strip() if bar else None, text[2] or "", via or "")))
    return out


def read_lock(text: str) -> dict[str, Confirmation]:
    return dict(_records(text))


def lock_problems(text: str) -> tuple[list[str], dict[str, int]]:
    """What a merge has left behind: messages, and the highest version of every rule that is recorded twice."""
    found: dict[str, set[Confirmation]] = {}
    for rule, c in _records(text):
        found.setdefault(rule, set()).add(c)
    twice = {rule: max(c.version for c in different) for rule, different in found.items() if len(different) > 1}
    marks = [i for i, line in enumerate(text.split("\n"), 1) if line.startswith(("<<<<<<<", "=======", ">>>>>>>", "|||||||"))]
    out = [f"line {marks[0]} is left from a merge conflict. Keep the lines of both sides and delete the marks"] if marks else []
    odd = [i for i, line in enumerate(text.split("\n"), 1) if line.strip() and not line.startswith("#") and not _records(line) and i not in marks]
    out += [f"line {odd[0]} is no confirmation standingrule could have written"] if odd else []
    return out + [f"{r} is recorded twice with different contents, probably after a merge. Somebody has to read its page and confirm it again" for r in sorted(twice)], twice


def write_lock(path: Path, lock: dict[str, Confirmation]) -> None:
    head = ("# Written by `standingrule confirm`: rule (and version, from 2 on), digest of the text a person read (=digest of the text with the same meaning before), date, how the answer came, who | the dates and replacements that person confirmed.\n"
            "# These hold until somebody confirms something else, whatever the page says. Protect this file with CODEOWNERS.\n")
    lines = [f"{k}{f'@{c.version}' if c.version > 1 else ''} {c.digest}{f'={c.same_as}' if c.same_as not in ('', c.digest) else ''} {c.date} {f'via={c.via} ' if c.via else ''}{c.by}{'' if c.terms is None else f' | {c.terms}'.rstrip()}" for k, c in sorted(lock.items())]
    if not all(x.isprintable() for x in lines):
        raise ValueError(f"nothing recorded: a line for {L.LOCK} would hold characters that cannot be seen")
    path.write_text(head + "".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")
