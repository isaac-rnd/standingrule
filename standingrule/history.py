"""What Git knows about a change: where it starts, which lines it touches, what pages and confirmations said before, and what other branches confirmed."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.project import CONFIG, Confirmation, Project, Rules, pages_folder, read_lock

HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)


def git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), "-c", "core.quotePath=false", *args], capture_output=True)      # bytes: a file name can hold any of them
    if r.returncode:
        raise ValueError(f"git {args[0]} failed: {T.clean((r.stderr.decode('utf-8', 'replace').strip().splitlines() or ['no message'])[-1])}")
    return r.stdout.decode("utf-8", "surrogateescape")


def _tip(root: Path, wanted: str | None) -> tuple[str, str]:
    """Name and commit of `wanted`, or of the main branch. Full names of branches, because anybody can push a branch or tag that is itself called `origin/main`."""
    names = [f"refs/remotes/{wanted}", f"refs/heads/{wanted}", wanted] if wanted else ["refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "refs/heads/master", "HEAD"]
    for name in names:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}"], capture_output=True, text=True)
        if r.returncode == 0:
            return name, r.stdout.strip()
    raise ValueError(f"no such commit: {wanted}" if wanted else "this is not a Git repository with a commit, so there is nothing to compare with")


def base_commit(root: Path, wanted: str | None) -> tuple[str, str]:
    """Where the change starts, and what it was compared with: the commit it shares with `wanted`, or with the main branch."""
    name, tip = _tip(root, wanted)
    found = git(root, "merge-base", tip, "HEAD").strip()
    return found, f"Compared with {T.code(_short(name))}, commit {found[:10]}." if wanted or name != "HEAD" else f"**Compared with the last commit ({found[:10]}) only**, because there is no branch called main or master. Name the branch with `--base`."


def _short(name: str) -> str:
    return re.sub(r"^refs/(?:remotes|heads)/", "", name)


def changed_lines(root: Path, base: str) -> dict[str, list[tuple[int, int]]]:
    """Path -> changed line ranges as the files are now, uncommitted work included. A pure deletion counts for the lines around it."""
    names = [n for n in git(root, "diff", "--name-only", "--relative", "--no-renames", "-z", base).split("\0") if n]
    out: dict[str, list[tuple[int, int]]] = {}
    for name in names:
        diff = git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", "--relative", base, "--", f":(literal){name}")
        spans = []
        for m in HUNK.finditer(diff):
            first, count = int(m[2]), int(m[3] or 1)
            spans.append((first, first + count - 1) if count else (first, first + 1))
        out[name] = spans or [(1, 10**9)]                                                     # Git calls it binary, such as SQL files in UTF-16
    for name in git(root, "ls-files", "-o", "--exclude-standard", "-z").split("\0"):
        if name:
            out[name] = [(1, 10**9)]                                                          # new and not yet added
    return out


def blob(root: Path, base: str, name: str) -> bytes | None:
    r = subprocess.run(["git", "-C", str(root), "show", f"{base}:./{name}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def before(root: Path, base: str, name: str) -> str:
    return L.decode(blob(root, base, name) or b"") or ""


def rules_before(p: Project, base: str, changes: dict) -> tuple[Rules, str]:
    """Pages and confirmations at the start of the change, read with today's date, and the page folder of that time."""
    try:
        folder = pages_folder(before(p.root, base, CONFIG) or "{}")
    except ValueError:
        folder = p.pages_dir
    names = [n for n in git(p.root, "ls-tree", "-r", "--name-only", "-z", base, "--", f"./{folder}").split("\0") if n]
    inside = [Path(n).relative_to(folder) if folder != "." else Path(n) for n in names]
    there = lambda n: n if folder == "." else f"{folder}/{n}"
    pages, _ = P.collect(p.root / folder, inside, lambda n: blob(p.root, base, there(n.as_posix())) if there(n.as_posix()) in changes else (p.root / folder / n).read_bytes() if (p.root / folder / n).is_file() else None)
    return Rules(pages, read_lock(before(p.root, base, L.LOCK)) if L.LOCK in changes else p.recorded, p.today, p.root / folder), folder


def _lock(root: Path, commit: str) -> dict[str, Confirmation]:
    return read_lock(before(root, commit, L.LOCK))


def _locks(root: Path, commits: str) -> list[dict[str, Confirmation]]:
    """rules.lock as it was in these commits. With --full-history, because Git otherwise leaves out the side of a merge that was not taken."""
    return [_lock(root, c) for c in git(root, "log", "-500", "--full-history", "--format=%H", commits, "--", f"./{L.LOCK}").split()]


def on_main(root: Path, wanted: str | None) -> tuple[str, dict[str, Confirmation], dict[str, Confirmation]]:
    """The main branch, its confirmations, and those among them that this branch does not know yet."""
    try:
        name, tip = _tip(root, wanted)
        merging = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", "MERGE_HEAD"], capture_output=True, text=True).stdout.split()
        known = [_lock(root, git(root, "merge-base", tip, head).strip()) for head in ["HEAD", *merging]]
    except ValueError:                                                                         # no Git, no commit, or a branch without a common start
        if wanted:
            raise
        return "", {}, {}
    theirs = _lock(root, tip)
    return _short(name), theirs, {r: c for r, c in theirs.items() if all(k.get(r) != c for k in known)}


@dataclass(frozen=True)
class Clash:
    """A confirmation that a merge has lost or mixed up."""
    level: str
    code: str
    rule: str
    path: str
    line: int
    message: str


def clashes(p: Project, was: Rules, base: str, changes: dict) -> list[Clash]:
    """Compare the confirmations with those of the base. Two branches can both make a version 2 of a rule, and whoever solves the conflict can take one side."""
    out: list[Clash] = []
    who = lambda c: f"{T.clean(c.by, 60)} on {T.clean(c.date, 20)}"
    again = "Settle the text of the page and let its owner confirm it once more: `standingrule confirm {} --by NAME` then gives it a number of its own, and all linked code is compared again"
    for rule, then in sorted(was.lock.items()) if L.LOCK in changes else []:
        now = p.lock.get(rule)
        if rule in p.twice or now and (now.version > then.version or now.version == then.version and now.meant == then.meant):
            continue
        if not now:
            out += [Clash("error", "confirmation-lost", rule, L.LOCK, 0, f"{who(then)} confirmed {rule}, and this change drops that line. Put it back. When a rule ends, its page says so and is confirmed")] if rule in p.pages else []
        elif now.version == then.version:
            out.append(Clash("error", "version-clash", rule, L.LOCK, 0, f"version {now.version} of {rule} is one text here (confirmed by {who(now)}) and another one on the branch it is compared with (by {who(then)}). {again.format(rule)}"))
        else:
            out.append(Clash("error", "version-clash", rule, L.LOCK, 0, f"{rule} goes back from version {then.version} (confirmed by {who(then)}) to version {now.version} (by {who(now)}). {again.format(rule)}"))
    ours: dict[tuple[str, int], set[str]] = {}
    for lock in _locks(p.root, f"{base}..HEAD"):
        for rule, c in lock.items():
            if c.terms is not None:                                                            # lines of an earlier format hold another kind of digest
                ours.setdefault((rule, c.version), set()).add(c.meant)
    for (rule, version), texts in sorted(ours.items()):
        now, then = p.lock.get(rule), was.lock.get(rule)
        if now and then and (now.version, now.meant) == (version, then.meant) == (then.version, then.meant) and texts - {now.meant}:
            out += [Clash("warning", "version-clash", rule, x.path, x.line, f"this branch once held another text as version {version} of {rule}, and the one of {who(now)} was kept. If this code was compared with the other text, compare it again")
                    for x in p.by_rule().get(rule, []) if x.version == version and x.path in changes]
    return out
