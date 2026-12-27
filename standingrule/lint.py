"""Check the links between code and rule pages. No model, no network."""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from dataclasses import asdict, dataclass
from math import log

from standingrule import __released__, approvals, deliver, history, review, setup
from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.project import Project


OLD = 180                # days after which the weekly check says how old this copy is


@dataclass(frozen=True)
class Finding:
    level: str           # error: the link is certainly broken. warning: a person should look. notice: worth knowing while reading this change
    code: str
    rule: str
    path: str
    line: int
    message: str


def lint(p: Project, base: str = "", reviews: str | None = None) -> tuple[list[Finding], list[Finding]]:
    """All findings, sorted. With `base`, the commit where a change starts, also what only a comparison shows, and apart from them the findings about rules that the change
    does not touch; with `reviews` whether the confirmations are approved."""
    out: list[Finding] = []
    linked = p.by_rule()

    for text in p.scan.map_problems:
        where, _, message = text.partition(": ")
        path, _, line = where.partition(":")
        out.append(Finding("error", "broken-map", "", path, int(line or 0), message))
    for path, line, rule, meant in p.scan.unread:
        out.append(Finding("warning", "unread-link", rule, path, line, f"`rule {rule}` has no colon, so it is not read as a link. Write `rule: {rule}`" if meant == rule else
                           f"`rule: {rule}` names no page in {p.pages_dir}/, so it is not treated as a link" + (f". Is it {meant}?" if meant else "")))
    for text in p.page_problems:
        out.append(Finding("warning", "page-skipped", "", p.pages_dir, 0, text))

    out += [Finding("error", "broken-lock", "", L.LOCK, 0, text) for text in p.lock_problems]

    for page in (p.pages[r] for r in sorted({*linked, *p.lock}) if r in p.pages):          # for all other pages the coverage line gives a count
        out += [Finding("warning", "page-header", page.id, p.rel(page), 0, f"{page.id}: {text}{'' if 'was taken from it' in text else '; ignored'}") for text in page.unread]
        out += [Finding("warning", "page-header", page.id, p.rel(page), 0, f"{page.id} names {x}, which has no page. A typing error would leave the old rule in effect") for x in p.nowhere(page.id)]
    for page in p.pages.values():
        if text := broken(page):
            out.append(Finding("error", "page-broken", page.id, p.rel(page), 0, f"{page.id} {text}"))
        if (page.id in p.lock or page.id in linked) and (text := unseen(page)):
            out.append(Finding("error" if page.id in p.lock else "warning", "hidden-text", page.id, p.rel(page), 0, f"{page.id} {text}"))

    for rule, places in sorted(linked.items()):
        if rule not in p.pages:
            out += [] if rule in p.lock else [Finding("error", "unknown-rule", rule, x.path, x.line, f"{rule} has no page in {p.pages_dir}/") for x in places]
            continue
        page, state = p.pages[rule], p.standing(rule)
        if state.word == "ended":
            way = f"Confirm {p.rel(page)} so that its `Still governs` counts" if page.still and not p.confirmed(rule) else "If it still governs old cases, its page has to say which (`Still governs: orders placed before ...`)"
            out += [Finding("error", "ended-rule", rule, x.path, x.line, f"{rule} is no longer in effect ({state.detail}); does this code still follow it?{'' if x.line else ' The link stands in ' + L.MAP + '.'} {way}") for x in places]
            continue
        if state.word in ("not approved", "not yet"):
            out += [Finding("warning", "not-in-effect", rule, x.path, x.line, f"{rule} is {state}") for x in places]
        if rule not in p.lock:
            out.append(Finding("warning", "unconfirmed", rule, places[0].path, places[0].line,
                               f"nobody has confirmed {rule}. For the question to its owner: {p.run} confirm {rule}"))
        elif not p.confirmed(rule):
            old = p.lock[rule]
            out += [Finding("warning", "page-changed", rule, x.path, x.line,
                            f"{p.rel(page)} changed since {old.by} confirmed it on {old.date}{p.moved(rule)}. Until a person confirms the change, the confirmed rule holds") for x in places]
        else:
            now = p.lock[rule]
            out += [Finding("warning", "older-version", rule, x.path, x.line,
                            f"{rule} changed: {now.by} confirmed version {now.version} on {now.date}, and " + (f"this code was compared with version {x.version}" if x.version else "no comparison with this code is recorded") + f". Compare, bring the code in line where it differs, then write {rule}@{now.version}")
                    for x in places if p.behind(x)]
            out += [Finding("warning", "unknown-version", rule, x.path, x.line, f"{rule} has only {now.version} confirmed version{'s' if now.version > 1 else ''}, not {x.version}")
                    for x in places if x.version > now.version]
        if page.doubt:
            out.append(Finding("warning", "in-doubt", rule, p.rel(page), 0, f"the owner of {rule} has had doubts since {page.doubt}. The rule holds until somebody confirms a new text"))
        if page.review and page.review < p.today:
            out.append(Finding("warning", "review-due", rule, p.rel(page), 0, f"{rule} was to be reviewed by {page.review}"))

    followed = deliver.once_linked(p, base)
    for rule, c in sorted(p.lock.items()):
        if rule not in p.pages:
            out.append(Finding("error", "page-missing", rule, L.LOCK, 0, f"{c.by} confirmed {rule} on {c.date}, and its page is gone. Restore it; when a rule ends, its page stays and says so (`Until:` or `Status: superseded`)"))
            continue
        for heir in p.waiting.get(rule, []):
            if heir.status in P.IN_EFFECT and heir.start <= p.today and p.standing(rule).binding:
                there = heir.id in p.pages
                says = f"{heir.id} says it replaces {rule}, which {c.by} confirmed" if rule in map(p.resolve, heir.replaces) else f"{rule} names {heir.id} as its successor, which nobody has confirmed"
                out.append(Finding("warning", "unconfirmed-end", rule, p.rel(heir), 0, f"{says}. {rule} holds until " + (f"a person has read and confirmed {p.rel(heir)}. For the question to its owner: {p.run} confirm {heir.id}" if there else f"{heir.id} has a page and is confirmed. If {rule} is over in any case, its page has to say so (`Status: superseded` or `Until:`) and be confirmed")))
        if rule not in linked and not p.confirmed(rule) and rule not in p.twice:
            out.append(Finding("warning", "page-changed", rule, p.rel(p.pages[rule]), 0, f"{p.rel(p.pages[rule])} changed since {c.by} confirmed it on {c.date}{p.moved(rule)}. Until a person confirms the change, the confirmed rule holds"))
        if rule in followed and all(L.is_test(x.path) for x in linked.get(rule, [])) and p.standing(rule).binding:
            out.append(Finding("warning", "link-lost", rule, p.rel(p.pages[rule]), 0,
                               f"{rule} is in effect and was confirmed on {c.date}, but " + ("only tests link to it" if rule in linked else "no code links to it any more")))
    for name, text in setup.altered(p.root, p.pages_dir):
        out.append(Finding("warning", "agent-instructions", "", name, 0, f"{text}{p.run} init"))
    if wrong := deliver.astray(p):
        out += [Finding("error", "agent-files", "", x, 0, "is a symbolic link or leads to other files. standingrule neither reads, writes nor deletes there; remove the link") for x in wrong]
    elif deliver.is_set_up(p):
        run = f"{p.run} sync"
        out += [Finding("warning", "unusual-name", x.rule, x.path, x.line, "agents are told about this place without its name, because the name could be read as a sentence") for x in p.scan.links if deliver.unusual(x) and x.rule in p.agreed]
        out += [Finding("warning", "unusual-name", r, x[0].path, x[0].line, f"agents are not told about {r}, because its number could be read as a sentence. That ends when a person has confirmed it") for r, x in sorted(linked.items()) if r in p.pages and not deliver.announced(p, r)]
        false, stale = deliver.check(p)
        out += [Finding("error", "agent-files", "", x, 0, f"tells coding agents something else than the pages and {L.LOCK} say. " + ("Never edit it by hand; run: " if deliver.announced(p, deliver.rule_of(x)) else "No page and no confirmation explains it; remove it with: ") + run) for x in false]
        if stale:
            out.append(Finding("warning", "agent-files", "", stale[0], 0, f"{T.count(len(stale), 'file')} for coding agents {'is' if len(stale) == 1 else 'are'} missing or out of date; run: {run}"))
    others: list[Finding] = []
    if base:
        out, others = compared(p, base, out, reviews)
    elif (p.root / L.VENDORED).exists() and (dt.date.fromisoformat(p.today) - dt.date.fromisoformat(__released__)).days > OLD:
        out.append(Finding("notice", "old-copy", "", L.VENDORED, 0, f"this copy of standingrule is from {__released__}. Nobody can call a copied file back, so please look whether there is a newer one"))
    order = {"error": 0, "warning": 1, "notice": 2}
    return sorted(out, key=lambda f: (order[f.level], f.path, f.line, f.rule)), others


def compared(p: Project, base: str, found: list[Finding], reviews: str | None = None) -> tuple[list[Finding], list[Finding]]:
    """The findings for one change, and those that are none of its business: whoever repairs a spelling mistake is not stopped by a rule that ended yesterday."""
    changes = history.changed_lines(p.root, base)
    was, _ = history.rules_before(p, base, changes)
    out = found + [Finding(x.level, x.code, x.rule, x.path, x.line, x.message) for x in history.clashes(p, was, base, changes)]
    out += [Finding("error", "not-approved", rule, L.LOCK, 0, text) for rule, text in approvals.missing(p, was, base, reviews)] if reviews is not None else []
    over = {f.rule for f in found if f.code == "ended-rule" and f.rule in was.agreed and was.standing(f.rule).word == "ended"}
    said = lambda rules, r: (rules.pages[r].digest, P.terms(rules.pages[r])) if r in rules.pages else None
    open_text = [r for r in sorted(p.lock) if r in p.pages and not p.confirmed(r) and said(p, r) != said(was, r)]
    near = lambda f: f.path in changes or f.rule in close or f.code == "agent-files" and close
    close = {r for r in {*p.pages, *p.lock} if L.LOCK in changes and p.recorded.get(r) != was.recorded.get(r) or said(p, r) != said(was, r)} | {x.rule for x in p.scan.links if x.path in changes}
    if any(f.code == "link-lost" for f in out):
        close |= {r for name in changes if (p.root / name).suffix.lower() not in L.NOT_CODE for r in review.links_removed(p, was, base, name)} | ({f.rule for f in out if f.code == "link-lost"} if L.MAP in changes else set())
    out, others = [f for f in out if f.level == "error" or near(f)], [f for f in out if not (f.level == "error" or near(f))]
    if not over and not open_text and not any(x.path in changes for x in p.scan.links):        # the rest costs time
        return out, others
    touched = {t.rule: t for t in review.touched(p, base)[0]}
    for r in (r for r in open_text if r in touched and touched[r].code):
        out.append(Finding("error", "unconfirmed-change", r, p.rel(p.pages[r]), 0, f"this change alters the page of {r} and the code that follows it ({', '.join(T.clean(x, 80) for x in touched[r].code[:3])}), and nobody has confirmed the new page. "
                           f"{T.clean(p.lock[r].by, 60)} confirmed another text on {T.clean(p.lock[r].date, 20)}. For the question to the owner: {p.run} confirm {r}"))
    out += [silent(p, r, touched[r].code, changes) for r in sorted(touched) if touched[r].code and r in p.lock and p.confirmed(r) and said(p, r) == said(was, r) and p.lock[r] == was.lock.get(r) and p.standing(r).binding]
    elsewhere = lambda f: f.code == "ended-rule" and f.rule in over - touched.keys()
    return [f for f in out if not elsewhere(f)], others + [f for f in out if elsewhere(f)]


def silent(p: Project, rule: str, files: list[str], changes: dict[str, list[tuple[int, int]]]) -> Finding:
    """Code changes and its rule does not. That is mostly right, and it is how a rule gets changed without its owner."""
    text, links = " ".join(p.pages[rule].body.split()), [x for x in p.by_rule()[rule] if x.path in files]
    path, line = links[0].path, links[0].line
    for x in links:                                                                            # the changed line itself, where that is known: a note elsewhere is not seen in the pull request
        first, last = review.extent(L.read(p.root / x.path) or "", x) if x.line else (0, 0)
        if hit := next((max(a, first) for a, b in changes[x.path] if a <= last and b >= first), 0):
            path, line = x.path, hit
            break
    return Finding("notice", "code-only", rule, path, line, f"this change touches code that follows {rule}, and the rule stays as it is: \"{T.clean(text, 200)}\" If the code now does something else, the rule has to change with it, and its owner decides")


def broken(page: P.Page) -> str:
    """Why nobody should confirm this page as it is; empty when nothing is wrong."""
    if re.search(r"(?m)^(?:<{7}|>{7})(?: |$)", page.body):
        return "holds marks of a merge conflict"
    seen = T.hidden(f"{page.title}\n{page.body}\n{page.still}")
    return f"holds characters that people cannot see and coding agents can ({seen})" if seen else ""


def unseen(page: P.Page) -> str:
    """Text that a wiki or GitHub does not show. Whoever confirms the page cannot have read it."""
    found = T.unrendered(f"{page.title}\n{page.body}")
    return f"holds {len(found)} piece{'s' if len(found) > 1 else ''} of text that readers of the page do not see and coding agents do: {'; '.join(f'`{x}`' for x in found[:3])}" if found else ""


def coverage(p: Project) -> dict:
    """What the check did not look at. Always shown, because silence would read as 'all is well'."""
    linked = {x.rule for x in p.scan.links if not L.is_test(x.path)}
    binding = [r for r in p.pages if p.standing(r).binding]
    return {"pages": len(p.pages), "in_effect": len(binding), "in_effect_and_linked": sum(r in linked for r in binding),
            "in_effect_unconfirmed": sorted(r for r in binding if r not in p.lock),
            "in_effect_without_link": sorted(r for r in binding if r not in linked),
            "unread_headers": sum(bool(g.unread) for g in p.pages.values()),
            "unlabelled": sum(p.standing(r).word == "unlabelled" for r in p.pages), "links": len(p.scan.links),
            "links_without_comparison": sum(not x.version and x.rule in p.pages and p.standing(x.rule).binding for x in p.scan.links),
            "old_cases_only": sorted(r for r in p.pages if p.standing(r).word == "old cases only"), "files_not_searched": p.scan.skipped}


def as_dict(f: Finding) -> dict:
    return asdict(f)


def github(f: Finding) -> str:
    """One annotation line that GitHub Actions shows on the pull request."""
    esc = lambda s: s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    where = f"file={esc(f.path).replace(',', '%2C').replace(':', '%3A')}" + (f",line={f.line}" if f.line else "")
    return f"::{f.level} {where},title=standingrule {f.code}::{esc(f.message)}"


WORD = re.compile(r"[A-Za-z]{3,}|\d+(?:\.\d+)?")
COMMON = set("the and for that this with from are not all has have was were been must may can will only when who which their them they into than then also but our out per any each other more less such does "
             "return def class import none true false self int str float bool list dict len else elif".split())


def words(text: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).replace("_", " ")
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in (x.lower() for x in WORD.findall(text)) if w not in COMMON]


def similar_code(p: Project, rule: str, limit: int = 5) -> list[tuple[str, int, str]]:
    """Python functions without a link that share unusual words or numbers with the page: places somebody may have forgotten."""
    page = p.pages[rule]
    query = {w for w in words(page.title + " " + page.body) if len(w) > 1}
    linked = {(x.path, x.name) for x in p.by_rule().get(rule, [])}

    present: dict[str, set[str]] = {}                                  # first a cheap look at whole files, because parsing all of them is slow
    for name in L.files(p.root, p.pages_dir):
        if name.endswith((".py", ".pyi")) and (text := L.read(p.root / name)):
            low = text.lower()
            present[name] = {w for w in query if w in low}
    seen = Counter(w for ws in present.values() for w in ws)
    rare = {w for w in query if seen[w] <= max(3, len(present) * 0.1)}

    scored = []
    for name, ws in present.items():
        if len(ws & rare) < 3:
            continue
        lines = (L.read(p.root / name) or "").split("\n")
        for first, last, function in L.functions("\n".join(lines)):
            shared = rare & set(words("\n".join(lines[first - 1:last])))
            if len(shared) >= 3 and (name, function) not in linked:
                scored.append((sum(log(1 + len(present) / seen[w]) for w in shared), name, first, function))
    return [(path, line, name) for _, path, line, name in sorted(scored, key=lambda x: (-x[0], x[1], x[2]))[:limit]]
