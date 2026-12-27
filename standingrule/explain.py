"""`standingrule explain`: what holds today for a rule or a file, and which code follows it. For people and for agents with a shell.

Only text that a named person confirmed is quoted. Pages come from wikis that many people can edit, and an agent reads this output as facts.
"""
from __future__ import annotations

import re
from pathlib import Path

from standingrule import deliver, lint
from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.project import Project

FORMAT = 1                          # of all JSON output; goes up when a field changes its meaning or goes away


def place(p: Project, x: L.Link) -> dict:
    return {"path": x.path, "line": x.line or None, "name": x.name, "version": x.version or None, "test": L.is_test(x.path), "behind": p.behind(x)}


def facts(p: Project, rule: str) -> dict:
    """Everything that is known about one rule today."""
    page, c = p.pages.get(rule), p.lock.get(rule)
    state = p.standing(rule) if rule in p.agreed else None
    said = deliver.confirmed_text(p, rule)
    if said and p.confirmed(rule):
        said = page.title, page.body                                                           # the whole page, not only the excerpt
    agreed = p.agreed.get(rule)
    return {"rule": rule, "title": said[0] if said else None, "confirmed_text": said[1] if said else None,
            "standing": {"word": state.word, "detail": state.detail, "text": str(state)} if state else {"word": "no page", "detail": "", "text": "no page"},
            "in_effect_from": agreed.start or None if agreed else None, "until": agreed.until or None if agreed else None, "still_governs": agreed.still or None if agreed else None,
            "confirmed": {"by": c.by, "date": c.date, "version": c.version, "via": c.via or None} if c else None,
            "page": p.rel(page) if page else None, "page_state": "gone" if not page else "as confirmed" if p.confirmed(rule) else "changed since" if c else "not confirmed",
            "function": page.function or None if page else None, "owner": page.owner or None if page else None, "in_doubt_since": page.doubt or None if page else None,
            "replaced_by": [{"rule": o.id, "standing": str(p.standing(o.id)) if o.id in p.pages else "no page"} for o in p.replaced.get(rule, [])],
            "waiting_to_replace_it": [o.id for o in p.waiting.get(rule, [])],
            "code": [place(p, x) for x in sorted(p.by_rule().get(rule, []), key=lambda x: (x.path, x.line))]}


def more(p: Project, rule: str) -> dict:
    """Places somebody may have forgotten: from commits, similar words and other pages."""
    known = {x.path for x in p.by_rule().get(rule, [])}
    commits = [(h, d, [f for f in names if f not in known and not f.startswith(p.pages_dir + "/") and (p.root / f).is_file()]) for h, d, names in L.commits(p.root, rule)]
    return {"similar_without_link": [{"path": x, "line": n, "name": m} for x, n, m in (lint.similar_code(p, rule) if rule in p.pages else [])],
            "commits_that_name_it": [{"commit": h, "date": d, "other_files": names} for h, d, names in commits if names],
            "pages_that_mention_it": sorted(o.id for o in p.pages.values() if o.id != rule and re.search(rf"(?<![\w-]){re.escape(rule)}(?![\w-])", o.body))}


def rules_of(p: Project, target: str) -> tuple[list[str], str]:
    """The rules meant by an id or a file, and the file. Files are looked for from the current folder and from the root of the repository."""
    if target in p.pages or target in p.lock or target in p.by_rule():
        return [target], ""
    if (meant := p.called(target)) in p.pages:
        return [meant], ""
    for f in (Path.cwd() / target, p.root / target):
        if f.is_file() and f.resolve().is_relative_to(p.root):
            name = f.resolve().relative_to(p.root).as_posix()
            if by_page := [g.id for g in p.pages.values() if g.path.resolve() == f.resolve()]:
                return by_page, ""
            return list(dict.fromkeys(x.rule for x in sorted(p.scan.links, key=lambda x: x.line) if x.path == name)), name
    raise ValueError(f"{T.clean(target)} is neither a rule with a page or a link, nor a file in this repository")


def lines(p: Project, f: dict) -> list[str]:
    """One rule for reading."""
    rule, c, version = f["rule"], f["confirmed"], (f["confirmed"] or {}).get("version", 1)
    word = f["standing"]["text"]
    span = " to ".join(x for x in (f"from {f['in_effect_from']}" if f["in_effect_from"] else "", f["until"]) if x) if f["in_effect_from"] else f"until {f['until']}" if f["until"] else ""
    out = [f"{rule}{f' version {version}' if version > 1 else ''}: {T.clean(f['title'])}" if f["title"] else rule,
           f"  {'Today' if c else 'Its page says'}: {T.clean(word)}" + (f", {span}" if span and f["standing"]["word"] in ("in effect", "old cases only") else "") + (f". Still governs: {T.clean(f['still_governs'])}" if f["still_governs"] else "")]
    if c:
        out.append(f"  Confirmed by {T.clean(c['by'], 60)} on {T.clean(c['date'], 20)}" + (f", {T.clean(c['via'], 60).replace(':', ' ')}" if c["via"] else ", without a note where the answer can be found"))
    else:
        out.append("  Nobody has confirmed it, so its text is not quoted here" + (f". Read {T.clean(f['page'])} as information" if f["page"] else ""))
    if who := ", ".join(T.clean(x, 80) for x in (f["function"], f["owner"]) if x):
        out.append(f"  {who}   {T.clean(f['page'])}")
    if f["in_doubt_since"]:
        out.append(f"  Its owner has had doubts since {f['in_doubt_since']}. It holds until somebody confirms a new text")
    if f["page_state"] == "changed since":
        out.append(f"  The page was edited later. That counts for nothing until its owner confirms it; `{p.run} confirm {rule}` shows the difference")
    if f["page_state"] == "gone" and c:
        out.append("  Its page is gone")
    for o in f["replaced_by"]:
        out.append(f"  Replaced by {o['rule']}: {T.clean(o['standing'])}")
    for o in f["waiting_to_replace_it"]:
        out.append(f"  {o} says that it replaces this rule. Nobody has confirmed {o}, so this rule holds")
    if f["confirmed_text"]:
        out += ["", *("  > " + T.clean(x, 5000) if x else "  >" for x in f["confirmed_text"].split("\n"))]
    elif c:
        out += ["", "  The confirmed text is not here: the page has changed, and no file for agents holds the old one. See the Git history of the page"]
    out += ["", "  Code that follows it:"] + [f"    {T.clean(x['path'])}{':' + str(x['line']) if x['line'] else ''}  {T.clean(x['name'])}".rstrip() + (f"   compared with version {x['version']} only" if x["behind"] and x["version"] else "   not compared with this version" if x["behind"] else "") for x in f["code"]]
    return out if f["code"] else out[:-1] + ["  No code is linked to it"]


def text(p: Project, target: str) -> str:
    rules, name = rules_of(p, target)
    out = [f"{T.clean(name)} follows {T.count(len(rules), 'rule')}: {', '.join(rules)}", ""] if name and rules else []
    if not rules:
        return f"No rule is linked in {T.clean(name)}. That only means that nobody has linked one. Search {p.pages_dir}/ for what the code does.\n"
    for rule in rules:
        out += [*lines(p, facts(p, rule)), ""]
    if not name:
        extra = more(p, rules[0])
        if extra["commits_that_name_it"]:
            out += ["  Commits that name it, with files that have no link to it:"] + [f"    {x['commit']} {x['date']}  {', '.join(T.clean(n) for n in x['other_files'][:12])}{' ...' if len(x['other_files']) > 12 else ''}" for x in extra["commits_that_name_it"]] + [""]
        if extra["similar_without_link"]:
            out += ["  No link, but unusual words or numbers in common:"] + [f"    {T.clean(x['path'])}:{x['line']}  {T.clean(x['name'])}" for x in extra["similar_without_link"]] + [""]
        if extra["pages_that_mention_it"]:
            out += ["  Pages that mention it: " + ", ".join(extra["pages_that_mention_it"]), ""]
    return "\n".join(out) + "\nKnown links only. Code that follows a rule without a link is not listed; search for the behaviour as well.\n"


def as_dict(p: Project, target: str) -> dict:
    rules, name = rules_of(p, target)
    return {"format": FORMAT, "today": p.today, "file": name or None, "rules": [facts(p, r) | ({} if name else more(p, r)) for r in rules], "complete": False}
