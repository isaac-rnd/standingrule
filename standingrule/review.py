"""Which business rules does a change touch? For the person who reviews a pull request, and for an agent before it finishes."""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Container
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from standingrule import deliver
from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.history import before, blob, changed_lines, clashes, git, rules_before
from standingrule.project import CONFIG, Project, Rules

LONG = 300                            # characters of a line that are looked at for names; the rest is data or minified code
FOR_AGENTS = re.compile(r"(?:.*/)?(?:(?:AGENTS?|CLAUDE|GEMINI)(?:\.[\w-]+)?\.md|\.(?:claude|github|gitlab|cursor|agents|codex|gemini|junie|zed|windsurf|vscode)/.*|\.(?:cursor|windsurf|cline)rules|\.mcp\.json|rules\.json|CODEOWNERS)"
                        r"|tools/standingrule[\w.-]*|\.gitlab-ci\.yml|bitbucket-pipelines\.yml|azure-pipelines[\w-]*\.ya?ml|Jenkinsfile", re.I)              # what agents load, and what decides whether the check runs


@dataclass
class Touched:
    rule: str
    what: list[str] = field(default_factory=list)
    text: list[str] = field(default_factory=list)                 # changed sentences of the page, '- ' and '+ '
    code: list[str] = field(default_factory=list)                 # files with linked code that changed, without tests


def _depth(line: str) -> int:
    return len(line) - len(line.lstrip())


def _block(lines: list[str], start: int, yaml: bool = False) -> int:
    """Last line of the block that begins on line `start`: everything indented below it, with closing brackets and `else` parts."""
    last, balance = start, 0
    count = lambda text: sum(text.count(c) for c in "([") - sum(text.count(c) for c in ")]")
    balance, marked = count(lines[start - 1]), lines[start - 1].lstrip().startswith(("@", "#["))      # an annotation belongs to what follows
    for i in range(start + 1, len(lines) + 1):
        line = lines[i - 1]
        if not line.strip():
            continue
        joined = re.match(r"\s*([)\]}{]|end\b|else\b|elif\b|except\b|catch\b|finally\b)", line) or balance > 0 or marked or (yaml and line.lstrip().startswith("- "))
        if _depth(line) < _depth(lines[start - 1]) or (_depth(line) == _depth(lines[start - 1]) and not joined):
            break
        if balance <= 0 and _depth(line) == _depth(lines[start - 1]):
            marked = marked and line.lstrip().startswith(("@", "#["))
        balance, last = balance + count(line), i
    if yaml:
        return last
    depth, opened = 0, False                                                                   # braces decide where there are any: text inside may stand at the left edge
    for i in range(start, len(lines) + 1):
        if not opened and i > last:
            break
        line = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|//.*", "", lines[i - 1])
        depth += line.count("{") - line.count("}")
        opened = opened or "{" in line
        if opened and depth <= 0:
            if i > start and _depth(lines[i - 1]) > _depth(lines[start - 1]):                  # a brace in a text was counted; the real end stands at the edge of the block
                edge = lines[start - 1][:_depth(lines[start - 1])] + "}"
                i = next((j for j in range(i, len(lines) + 1) if lines[j - 1].startswith(edge)), i)
            return max(last, i)
    return last


def _routine(lines: list[str], start: int) -> int:
    """Last line of an SQL function, procedure or trigger, which has semicolons and further statements inside."""
    quote, depth = "", 0
    for i in range(start, len(lines) + 1):
        line = re.sub(r"--.*", "", lines[i - 1])
        if not quote and not depth and i > start and re.match(r"(create|alter|drop|grant|go|/)(?!\w)", line, re.I):
            return i - 1
        for m in re.finditer(r"(\$\w*\$)|\bend\s+(?:if|loop|while|repeat|for)\b|\b(end\s+case|end|begin|case)\b", line, re.I):
            if m[1]:
                if quote == m[1]:
                    return i
                quote = quote or m[1]
            elif m[2] and not quote:
                depth += 1 if m[2].lower() in ("begin", "case") else -1
                if depth <= 0 and m[2].lower() == "end":
                    return i
    return len(lines)


def extent(text: str, link: L.Link) -> tuple[int, int]:
    """First and last line of the code that a comment speaks about: the function, the SQL statement or the block below it."""
    lines, n = text.split("\n"), link.line
    if link.path.endswith((".py", ".pyi")):
        own = [d for d in L.functions(text) if d[2] == link.name]
        around, below = [d for d in own if d[0] <= n <= d[1]], [d for d in own if d[0] > n]
        if around or below:
            first, last, _ = max(around) if around else min(below)
            return min(first, n), last
    m = L.TAG.search(lines[n - 1])
    code = lines[n - 1][:m.start()].rstrip() if m else ""
    if code:                                                                                   # the comment stands behind code
        return n, _block(lines, n) if code.endswith(("{", ":", "(", "[")) else n
    start = L.code_below(lines, n) or n
    if link.path.lower().endswith(".sql"):
        if re.match(r"\s*(create|alter)\b.*\b(function|procedure|trigger|package)\b", lines[start - 1], re.I):
            return n, _routine(lines, start)
        return n, next((i for i in range(start, len(lines) + 1) if lines[i - 1].rstrip().endswith(";")), len(lines))
    if link.path.lower().endswith(L.C_LIKE):
        start = L.c_head(lines, start)
    return n, _block(lines, start, link.path.endswith((".yml", ".yaml")))


ASSIGNED = re.compile(r"([^=(]+?)\s*(?:\*\*|//|<<|>>|[-+*/|&%^@:])?(?<![<>!])=(?![=>])")
HOLDER = re.compile(r"\s*(?:[\w@]+\s+)*(?:class|struct|interface|object|namespace|enum|module|impl|trait)\b", re.I)


def _names(line: str) -> list[str]:
    """What a line defines: `GRACE = 21`, `A, B = 1, 2`, `RATES["x"] = 3`, `private static final int LIMIT = 4;`, or a function."""
    line = line[:LONG]
    m = ASSIGNED.match(line)
    if not m:
        m = L.DEFINITION.match(line)
        return [next(g for g in m.groups() if g)] if m else []
    left = re.sub(r":.*", "", re.sub(r"\[[^\]]*\]|<[^<>]*>", "", re.sub(r"<[^<>]*>", "", m[1])))
    return [words[-1] for part in left.split(",") if (words := re.findall(r"(?<![\w.$])[A-Za-z_$][\w$]*", part))]


def _changed_names(lines: list[str], spans: list[tuple[int, int]]) -> set[str]:
    """Names of constants and functions, at the top of the file or directly in a class, that hold a changed line."""
    out: set[str] = set()
    changed = {i for a, b in spans for i in range(max(a, 1), min(b, len(lines)) + 1)}
    around: list[str] = []                                                                     # the line and what it stands in, outermost first
    for i, line in enumerate(lines, 1):
        if line.strip() and not re.match(r"\s*[)\]}]", line):
            while around and _depth(around[-1]) >= _depth(line):
                around.pop()
            around.append(line[:LONG])
        if i in changed:
            for outer in around:
                out.update(_names(outer))
                if not HOLDER.match(outer):                                                    # what is inside a function is its own affair
                    break
    return out


def _count(text: str, known: Container[str]) -> Counter:
    """How often a file links to each version of a rule."""
    refs = [ref for line in text.split("\n") if (m := L.TAG.search(line)) for ref in L.references(m[1])]
    return Counter(ref for ref in refs if ref[0] in known or re.search(r"-.*\d", ref[0]))


def links_removed(p: Project, was: Rules, base: str, name: str) -> set[str]:
    """Rules that this file followed at `base` and does not follow any more."""
    old, new = (_count(text, p.pages.keys() | was.pages.keys()) for text in (before(p.root, base, name), L.read(p.root / name) or ""))
    return set(_by_rule(old) - _by_rule(new))


def _by_rule(count: Counter) -> Counter:
    out: Counter = Counter()
    for (rule, _), n in count.items():
        out[rule] += n
    return out


def _sentences(page: P.Page) -> list[str]:
    head = [x for x in P.terms(page).split(" | ") if x]
    return head + [" ".join(x.split()) for x in re.split(r"(?<=[.!?])\s+|\n+", f"{page.title}\n{page.body}") if x.strip()]


def difference(old: P.Page, new: P.Page) -> list[str]:
    """What a page says now that it did not say before, sentence by sentence."""
    return _changes(_sentences(old), _sentences(new))


def _changes(a: list[str], b: list[str]) -> list[str]:
    out = []
    for tag, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            out += ["- " + x for x in a[i:j]] + ["+ " + x for x in b[k:m]]
    return out


def changed_text(p: Project, rule: str) -> list[str]:
    """What the page says now against what a person confirmed, as far as the Git history of this clone still holds that text."""
    page, c = p.pages[rule], p.lock[rule]
    try:
        seen = set(git(p.root, "log", "-1000", "--name-only", "--format=", "-z", "--relative", "--", f"./{p.pages_dir}").split("\0"))      # it may have had another place
        places = [p.rel(page), *sorted(n for n in (x.strip("\n") for x in seen) if n != p.rel(page) and (Path(n).name == page.path.name or rule in Path(n).stem))[:5]]
        for commit in git(p.root, "log", "-200", "--format=%H", "--", *(f":(literal){n}" for n in places)).split():
            for text in filter(None, (before(p.root, commit, n) for n in places)):
                was = P.parse(text, page.path)
                if c.digest in (was.whole if c.terms is None else was.digest, P.quoted(was.title, was.body)):
                    return difference(was, page) or ["only the header changed"]
    except (ValueError, OSError):
        pass
    return ["the text confirmed before is not in the Git history here, so the difference cannot be shown"]


def _page_notes(p: Project, was: Rules, folder: str, changes: dict, base: str, note) -> dict[str, list[str]]:
    """Notes about changed pages, and the changed sentences of each. Pages are compared by id: a page can move, and so can the whole folder."""
    texts: dict[str, list[str]] = {}
    for rule in sorted(set(was.pages) | set(p.pages)):
        then, page = was.pages.get(rule), p.pages.get(rule)
        if not page:
            note(rule, "**page removed**")
            continue
        old_name = then.path.relative_to(p.root).as_posix() if then else ""
        if then and then.whole == page.whole and (folder != p.pages_dir or p.rel(page) not in changes and old_name not in changes):
            continue
        moved = f", moved from {T.path(old_name)}" if then and old_name != p.rel(page) and folder == p.pages_dir else ""
        more = [f"{what} was '{T.plain(a or '-')}', is '{T.plain(b or '-')}'" for what, a, b in (("owner", then.owner, page.owner), ("review date", then.review, page.review)) if a != b] if then else []
        note(rule, ("**page**" if then else "**new page**") + moved + (", not confirmed since" if rule in p.lock and not p.confirmed(rule) else "") + "".join(f", {x}" for x in more))
        if then:
            texts[rule] = difference(then, page)
            if not texts[rule] and then.whole != page.whole:                                   # nothing that standingrule reads: show the lines as they are
                old, new = (x.replace("\r\n", "\n").split("\n") for x in (before(p.root, base, old_name), L.read(page.path) or ""))
                texts[rule] = _changes(old, new)
    return texts


def _moved(p: Project, base: str, changes: dict) -> dict[str, str]:
    """New path -> old path of linked files that only moved: the same text, and all their links are still read. Line ends don't count, because Git writes others on Windows."""
    links: dict[str, set[str]] = {}
    for x in p.scan.links:
        links.setdefault(x.path, set()).add(x.rule)
    same = lambda data: data.replace(b"\r\n", b"\n")
    gone = {same(data): n for n in changes if not (p.root / n).exists() and (data := blob(p.root, base, n))}
    out = {}
    for n in sorted(set(links) & set(changes)) if gone else []:
        data = same((p.root / n).read_bytes()) if (p.root / n).is_file() else b""
        if data in gone and blob(p.root, base, n) is None and _by_rule(_count(L.decode(data) or "", p.pages)).keys() <= links[n] and gone[data] not in out.values():
            out[n] = gone[data]
    return out


def touched(p: Project, base: str) -> tuple[list[Touched], dict[str, list[str]], list[str], list[str]]:
    """Rules whose page, confirmation, link or linked code changed; other changed files that hold linked code; changed files without any link; and remarks."""
    changes = changed_lines(p.root, base)
    out: dict[str, Touched] = {}
    note = lambda rule, text: out.setdefault(rule, Touched(rule)).what.append(text)

    by_path = {p.rel(g): g.id for g in p.pages.values()}
    was, folder = rules_before(p, base, changes)
    in_pages = lambda name: any(d != "." and name.startswith(d + "/") for d in (p.pages_dir, folder))
    texts = _page_notes(p, was, folder, changes, base, note)
    for rule, text in texts.items():
        out[rule].text = text
    remarks = [f"**This change moves the folder of the rule pages** from {T.path(folder)} to {T.path(p.pages_dir)} ({CONFIG}). Is the new folder protected as the old one was?"] if folder != p.pages_dir else []
    own = {n for r in {*p.pages, *p.lock, *was.lock} for n in deliver.names(r)}                # `standingrule lint` compares these word by word
    if special := sorted(n for n in changes if n not in own and FOR_AGENTS.fullmatch(n) and not in_pages(n)):
        remarks.append(f"**Changed instructions or settings for coding agents and checks:** {_some([T.path(n) for n in special])}. `standingrule` does not judge what they say.")
    if L.LOCK in changes:
        old = was.recorded
        for rule in sorted(set(old) | set(p.recorded)):
            a, b = old.get(rule), p.recorded.get(rule)
            if a != b and b and (now := p.lock[rule]) == was.lock.get(rule):
                note(rule, "the same confirmation in the present format")
            elif a != b:
                other = a and b and a.version == b.version and was.lock[rule].meant != p.lock[rule].meant
                same = a and b and a.version == b.version and not other and (a.digest != b.digest if a.terms is not None else out.get(rule) and out[rule].text)
                note(rule, f"confirmed by {T.plain(now.by, 80)} on {T.plain(now.date)}{f' as version {now.version}' if now.version > 1 else ''}" + (f" (**before: version {a.version}**)" if a and a.version > now.version else "")
                     + (f" (**version {b.version} was another text before**)" if other else " (**as the same rule in other words**)" if same and p.standing(rule).word != "ended" else "") if b else "**confirmation removed**")
    for x in clashes(p, was, base, changes):
        if x.level == "warning":                                                               # the errors stand in the table already
            note(x.rule, f"**{x.message}**, see {T.path(x.path)}")
    then_map, now_map = ({(path, key, *ref) for _, path, key, refs in L.map_entries(t) for ref in refs} for t in (before(p.root, base, L.MAP), L.read(p.root / L.MAP) or ""))
    place = lambda path, key: T.path(f"{path}#{key}" if key else path)
    if L.MAP in changes:
        for path, key, rule, version in sorted(now_map - then_map):
            note(rule, f"link to {place(path, key)} {'now says version ' + str(version) if any(x[:3] == (path, key, rule) for x in then_map) else 'added'}")
        for path, key, rule, _ in sorted(then_map - now_map):
            if not any(x[:3] == (path, key, rule) for x in now_map):
                note(rule, f"**link removed** from {place(path, key)}")

    moved, lost, come = _moved(p, base, changes), [], {}
    nearby, silent, code = {}, [], {}                                                          # code: rule -> linked places that this change touches
    exact = lambda v: v if v is L.MISSING else json.dumps(v, sort_keys=True)                   # 0 is not false here
    for name, spans in sorted(changes.items()):
        if name in by_path or name.startswith(L.GENERATED) or name in (L.LOCK, L.MAP) or (p.pages_dir != "." and in_pages(name)):
            continue
        if name in moved:
            for rule in sorted({x.rule for x in p.scan.links if x.path == name}):
                note(rule, f"moved from {T.path(moved[name])} to {T.path(name)}, not changed")
        if name in moved or name in moved.values():
            continue
        old, new = before(p.root, base, name), L.read(p.root / name) or ""
        lines, names, told = new.split("\n"), None, False
        settings = sorted({(key, rule) for path, key, rule, _ in then_map | now_map if path == name})
        for key, rule in settings:                                                            # from rules.map: compare the value itself
            then, today = L.value(name, old, key) if key else old, L.value(name, new, key) if key else new
            if exact(then) != exact(today):
                code.setdefault(rule, set()).add((name, key))
                note(rule, f"code {f'{T.code(key)} in ' if key else ''}{T.path(name)}" + (" (**gone**)" if today is L.MISSING or not (p.root / name).exists() else ""))
                told = True
        here = [x for x in p.scan.links if x.path == name and x.line]
        for link in here:
            first, last = extent(new, link)
            if any(a <= last and b >= first for a, b in spans):
                code.setdefault(link.rule, set()).add((name, link.name))
                note(link.rule, f"{'test' if L.is_test(name) else 'code'} {T.code(link.name)} in {T.path(name)}" if link.name else T.path(name))
                told = True
                continue
            names = _changed_names(lines, spans) if names is None else names
            used = sorted(names & set(re.findall(r"[A-Za-z_$][\w$]*", "\n".join(lines[first - 1:last]))))
            if used:
                code.setdefault(link.rule, set()).add((name, link.name))
                note(link.rule, f"{', '.join(f'`{x}`' for x in used)}, used by {T.code(link.name or 'the linked code')} in {T.path(name)}")
                told = True
        refs, refs_now = (_count(text, p.pages.keys() | was.pages.keys()) for text in (old, new))
        gone = _by_rule(refs) - _by_rule(refs_now)
        lost += [(rule, name) for rule in gone]
        for rule in _by_rule(refs_now) - _by_rule(refs) if here else ():
            come.setdefault(rule, []).append(name)
        for (rule, version), n in sorted((refs_now - refs).items()):
            if version and rule not in gone and _by_rule(refs_now)[rule] == _by_rule(refs)[rule]:
                note(rule, f"link in {T.path(name)} now says version {version}")
                told = True
        if (here or settings) and not told and not gone:
            nearby[name] = sorted({x.rule for x in here} | {rule for _, rule in settings})
        elif not here and not settings and not gone and Path(name).suffix.lower() not in L.NOT_CODE and not FOR_AGENTS.fullmatch(name):
            silent.append(name)
    for rule, name in lost:                                                                    # a file that moved and changed at the same time
        there = come.get(rule) if not (p.root / name).exists() else None
        note(rule, f"**link moved** from {T.path(name)} to {T.path(there.pop(0))}" if there else f"**link removed** from {T.path(name)}")
    for rule in [r for r in out if r in p.pages]:                                              # what else depends on it
        rest = sorted({f"{T.code(x.name)} in {T.path(x.path)}" if x.name else T.path(x.path) for x in p.by_rule().get(rule, []) if (x.path, x.name) not in code.get(rule, set()) and not L.is_test(x.path)})
        if (rule in code or texts.get(rule)) and rest:                                       # when only the page changed, these are the places to look at
            note(rule, f"**also linked, not changed here:** {', '.join(rest[:5])}{f' and {len(rest) - 5} more' if len(rest) > 5 else ''}")
        if any(x.startswith(("**page", "**new page", "confirmed by")) for x in out[rule].what):
            if rule in was.pages and was.pages[rule].replaces == p.pages[rule].replaces and (rule in was.lock) == (rule in p.lock):
                continue                                                                       # it replaced the same rules before this change
            for old in sorted(r for r, heir in p.pairs() if heir == rule):
                word = {"ended": f"**ended by {rule}**", "old cases only": f"replaced by {rule} for newer cases"}.get(p.standing(old).word, f"{rule} says that it replaces this rule")
                note(old, word + ("" if p.signed(rule) else f"; nobody has confirmed {rule}"))
    for rule in sorted(set(p.pages) & set(was.pages)):                                         # a rule can begin or end because another page changed
        a, b = was.standing(rule), p.standing(rule)
        if a.word != b.word and {a.word, b.word} & {"in effect", "old cases only"} and not any("ended by" in x or "for newer cases" in x for x in (out[rule].what if rule in out else [])):
            note(rule, f"**was '{T.plain(a)}', is now '{T.plain(b)}'**")
    for t in out.values():
        t.what, t.code = list(dict.fromkeys(t.what)), sorted({path for path, _ in code.get(t.rule, ()) if not L.is_test(path)})
    return [out[r] for r in sorted(out)], nearby, silent, remarks


def _some(items: list[str]) -> str:
    return ", ".join(items[:15]) + (f" and {len(items) - 15} more" if len(items) > 15 else "")


def markdown(p: Project, rows: list[Touched], nearby: dict[str, list[str]], silent: list[str], remarks: list[str] = [], compared: str = "") -> str:
    out = ["### Business rules touched by this change", ""]
    if rows:
        out += ["| Rule | Standing | Owner | Touched |", "|---|---|---|---|"]
        for t in rows:
            page = p.pages.get(t.rule)
            name = f"{T.link(t.rule, p.rel(page))} {T.plain(page.title)}" if page else t.rule
            state = f"{'' if t.rule in p.lock or not p.standing(t.rule).binding else 'not confirmed by anybody; its page says: '}{p.standing(t.rule)}" if page else "no page"
            behind = " **Some linked code was not compared with this version of the rule.**" if any(p.behind(x) for x in p.by_rule().get(t.rule, [])) else ""
            out.append(f"| {name} | {T.plain(state)} | {T.plain(page.owner) if page and page.owner else '-'} | {'; '.join(t.what)}.{behind} |")
        out += ["", "Does the change still do what these pages say? If a rule itself changes, its owner decides."]
        for t in (t for t in rows if t.text):
            out += ["", f"What the page of {t.rule} says now (`+`) and said before (`-`):", "", "```diff", *(T.clean(x, 2000).replace("```", "'''") for x in t.text[:20]), *([f"  ... {len(t.text) - 20} more lines"] if len(t.text) > 20 else []), "```"]
    elif nearby:
        out.append("No page, confirmation or link was changed. Whether linked code is affected needs a look:")
    else:
        out.append("No linked code, page or confirmation was changed.")
    if p.lock_problems:
        out += ["", f"**{L.LOCK} is damaged:** {T.plain('; '.join(p.lock_problems))}."]
    for x in remarks:
        out += ["", x]
    if wrong := deliver.astray(p):
        out += ["", f"**Symbolic links where standingrule writes files for coding agents:** {_some([T.code(x) for x in wrong])}. `standingrule sync` refuses to write there."]
    false, stale = deliver.check(p) if deliver.is_set_up(p) and not wrong else ([], [])
    if false:
        out += ["", f"**Coding agents are told something else than the pages and {L.LOCK} say:** {_some([T.code(x) for x in false])}. Somebody may have edited these files by hand."]
    if stale:
        out += ["", f"Missing or out of date for coding agents, so a rule may not reach them: {_some([T.code(x) for x in stale])}. `standingrule sync` repairs that."]
    if nearby:
        out += ["", "Changed elsewhere in files that also hold linked code: " + _some([f"{T.code(k)} ({', '.join(v)})" for k, v in nearby.items()]) + ". The linked code may depend on it."]
    if silent:
        out += ["", "Changed files without a link to any rule: " + _some([T.code(x) for x in silent]) + ". A rule may still apply there."]
    out += ["", (compared + " " if compared else "") + "Written by `standingrule review`. It sees comments, pages and confirmations. It does not see what the code does."]
    return "\n".join(out) + "\n"
