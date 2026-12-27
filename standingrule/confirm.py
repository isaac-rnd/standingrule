"""`standingrule confirm`: ask the owner of a rule, and record what a person has confirmed."""
from __future__ import annotations

import argparse
import datetime as dt
import re
from dataclasses import replace

from standingrule import deliver, history, lint, review
from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.project import VIA, Confirmation, Project, Rules, write_lock


def ends(p: Project, now: Rules, rule: str) -> list[str]:
    """What confirming a page takes out of force, one line for each older rule. `now` is the state after it."""
    out = []
    for old in sorted(r for r, heir in now.pairs() if heir == rule):
        page, start, held = p.pages[old], p.pages[rule].start, now.agreed[old].still
        if now.standing(rule).word in ("not approved", "ended"):
            out.append(f"It says that it replaces {old}, but {rule} is {T.clean(now.standing(rule))}, so {old} is {now.standing(old).word}.")
            continue
        line = f"It {'will replace' if start > p.today else 'replaces'} {old}{f' on {start}' if start > p.today else ''}: {T.clean(page.title)}" + (f", owner {T.clean(page.owner)}" if page.owner else "")
        over = now.agreed[old].until and now.agreed[old].until < p.today
        out.append(line + (f". {old} still governs: {T.clean(held)}." if held and not over else f". {old} then governs nothing any more.")
                   + (f" Its page says `Still governs: {T.clean(page.still)}`, which counts only when somebody confirms {old} as well." if page.still and page.still != held else ""))
    return out + remarks(now, rule)


def remarks(now: Rules, rule: str) -> list[str]:
    """What a person who confirms this page should look at once more."""
    heir = now.pages[rule].replaced_by
    holds = heir and not now.signed(now.resolve(heir)) and now.resolve(heir) != rule and now.standing(rule).binding
    return ([f"It names {T.clean(x)}, which has no page. Is that a typing error?" for x in now.nowhere(rule)]
            + ([f"It names {heir} as its successor, which nobody has confirmed. So {rule} holds until somebody confirms {heir} as well. If {rule} ends in any case, its page needs `Until:` with the last day."] if holds else []))


def overdue(p: Project, rule: str) -> str:
    """The expensive fact first: the rule is over and the program still follows it."""
    page, state, places = p.agreed[rule], p.standing(rule), [x for x in p.by_rule().get(rule, []) if not L.is_test(x.path)]
    if state.word != "ended" or not places or p.pages[rule].still and not (page.until and page.until < p.today):      # the page says already which cases it still governs
        return ""
    ended = page.until if page.until and page.until < p.today else ""
    since = f"ended on {ended}, {T.count((dt.date.fromisoformat(p.today) - dt.date.fromisoformat(ended)).days, 'day')} ago" if ended else f"is over ({state.detail})"
    return f"This rule {since}, and the program still follows it in {T.count(len(places), 'place')}. Should that stop, or does the rule still hold for some cases?"


def ask_owner(p: Project, rules: list[str]) -> int:
    """`standingrule confirm ID` without --by: the message with which a developer asks the owner."""
    then = p.with_lock({**p.lock, **{r: Confirmation(p.pages[r].digest, p.today, "the owner", terms=P.terms(p.pages[r])) for r in rules}})
    for r in rules:
        page = p.pages[r]
        if not P.says_example(page):
            print(f"{r} has no example with numbers. Add a line such as `Example: delivered on 1 March, sent back on 17 March: accepted` to {T.clean(p.rel(page))} first. Added after the answer, it changes the text, and the owner has to be asked again.\n")
        print(f"Nothing is recorded yet. Send this to the owner of {r} ({T.clean(page.owner) or 'the page names none'}):\n")
        late = overdue(p, r)
        dates = [x for x in P.terms(page).split(" | ") if x and not x.startswith(("In effect from: ", "Until: "))]                 # those stand in the sentence after it
        said = [*([f"You are asked because its page names {T.clean(page.owner)} as the owner of this rule.", ""] if page.owner else []), *([late, ""] if late else []), f"{r}: {page.title}", *([" | ".join(dates)] if dates else []), P.lasts(page), *(f"Not read: {x}" for x in page.unread), "", *(f"> {x}" for x in page.body.split("\n")), ""]
        if r in p.lock and not p.confirmed(r):
            said += [f"Changed since {p.lock[r].by} confirmed it on {p.lock[r].date}{p.moved(r)}:", *review.changed_text(p, r), ""]
        said += [*(x for x in [*ends(p, then, r), ""] if x or said[-1]), "Please answer with one of these:", *(["1. It is over. The program should stop doing this.", "2. It still holds for some cases, namely: ..."] if late else ["1. Yes, this is right and complete.", "2. No, it has to be different: ... (Or: I am not sure. I will find out until ...)"]),
                 "3. This is not my rule. Please ask: ...", "", f"Reference: {r} {P.reference(page)}"]
        print("\n".join("  " + T.clean(x, 5000) if x else "" for x in said))
        if late:
            print(f"\nIt is over: change the code and take the comment `rule: {r}` out. It still holds for some cases: write them into the header of the page, as `Still governs: ...`, and ask once more.\n")
            continue
        print(f"""
When the owner has said yes, with the date of the answer or the number of a ticket:
  {p.run} confirm {r} --text {P.reference(page)} --via mail:{p.today} --by "Name of the owner"
When the owner is not sure, write `In doubt since: {p.today}` into the header of the page. The rule then still holds, and everybody sees the doubt.
""")
    return 2


def _approve(page: P.Page, today: str) -> tuple[P.Page, str]:
    """An answer saved by `standingrule answer`, as a page that binds from today."""
    text = page.path.read_text(encoding="utf-8")
    text = re.sub(r"(?im)^(?!#)([^\n]*?\bStatus:[*_ ]*)draft\b", r"\g<1>approved", text, count=1)
    text = re.sub(r"(?im)^(?!#)([^\n]*?\bIn effect from:[*_ ]*)-(?=[ \t]*(?:\||$))", rf"\g<1>{today}", text, count=1)
    return P.parse(text, page.path), text


def unfit(p: Project, rules: list[str]) -> list[str]:
    """What has to be put right on a page before anybody can say yes to it."""
    bad = []
    for r in (r for r in rules if r in p.pages):
        if not p.pages[r].body.strip():
            bad.append(f"{r} has only a title. Write into {T.clean(p.rel(p.pages[r]))} what holds")
        if text := lint.broken(p.pages[r]):
            bad.append(f"{r} {text}. Remove them from {p.rel(p.pages[r])} first")
        if text := lint.unseen(p.pages[r]):
            bad.append(f"{r} {text}. Remove it from {p.rel(p.pages[r])}, or write it as ordinary text")
        if late := [x for x in p.pages[r].unread if "not read" in x or "not a date" in x and not x.startswith("'Review")]:
            bad.append(f"{r} would hold without what its page says: {'; '.join(T.clean(x) for x in late)}")
        if r in p.lock and p.pages[r].start > p.today and p.standing(r).binding:
            bad.append(f"{r} is in effect, and its page now starts on {p.pages[r].start}. Until then nothing would apply. Restore the page, write the new text on a page of its own with `Replaces: {r}`, and confirm that one")
    return bad


def confirm(a: argparse.Namespace, p: Project) -> int:
    if a.by is not None and not a.by.strip():
        raise ValueError("--by needs the name of the person who read the page")
    if a.via and not VIA.fullmatch(a.via):
        raise ValueError("--via says where the answer can be found, as a kind and a date or number: mail:2026-12-20, chat:..., call:..., meeting:..., ticket:SHOP-12, pull-request:41")
    rules = list(dict.fromkeys(map(p.called, a.rules)))
    if a.by is None:
        if bad := [f"no page for {T.clean(r)}" for r in rules if r not in p.pages] + unfit(p, rules):                    # nobody should be asked for an answer that cannot be recorded
            raise ValueError("not ready for the owner: " + "; ".join(bad))
        return ask_owner(p, rules)
    bad = [f"no page for {T.clean(r)}" for r in rules if r not in p.pages]
    by = T.clean(" ".join((a.by or "").replace("|", "/").split()))
    if by.startswith("via="):
        raise ValueError("--by needs the name of a person")
    if a.text:
        if len(rules) != 1:
            raise ValueError("--text belongs to one page. Confirm one rule at a time")
        if not bad and P.reference(p.pages[rules[0]]) != a.text:
            bad.append(f"the page of {rules[0]} is not the text that the owner was asked about ({T.clean(a.text, 20)}); it now has the reference {P.reference(p.pages[rules[0]])}. Ask again with `{p.run} confirm {rules[0]}`")
    rest = [x for x in p.lock_problems if not x.startswith("line ") and x.split()[0] not in rules]
    bad += [f"{L.LOCK} is damaged: {x}" for x in [*(x for x in p.lock_problems if x.startswith("line ")), *rest]]
    main, theirs, news = history.on_main(p.root, a.base)
    bad += [f"{T.clean(main)} holds a confirmation of {r} that this branch does not know yet (version {news[r].version}, by {T.clean(news[r].by, 60)} on {T.clean(news[r].date, 20)}). Take it over first with `git merge {T.clean(main)}`, so that nobody loses the other text"
            for r in rules if r in news and p.recorded.get(r) != news[r]]
    bad += unfit(p, rules)
    for r in (r for r in rules if r in p.pages and p.confirmed(r) and p.lock[r].via and not a.via and p.recorded.get(r) == p.lock[r]):
        bad.append(f"{r} is confirmed already, by {T.clean(p.lock[r].by, 60)} on {T.clean(p.lock[r].date, 20)} ({T.clean(p.lock[r].via, 60)}), and its page has not changed. Was there a new answer? Then say with --via where it can be found")
    if bad:                                                                                    # all or nothing
        raise ValueError("nothing confirmed: " + "; ".join(bad))

    pages, lock, answers, facts = dict(p.pages), dict(p.lock), {}, {}
    for r in rules:
        page, old = pages[r], p.lock.get(r)
        moved, text_changed = p.moved(r) if old else "", old is not None and old.digest != (page.whole if old.terms is None else page.digest)
        if page.kind == "answer" and page.status == "draft":                                  # it becomes binding here
            pages[r], answers[page.path] = _approve(page, p.today)
            page = pages[r]
        later = old is not None and old.terms is not None and P.with_terms(page, old.terms).start != page.start
        version = p.twice.get(r, old.version if old else 1)
        facts[r] = old, moved, text_changed and not a.same_meaning or r in p.twice, later and not a.same_meaning, version
        meant = "" if not old or r in p.twice or text_changed and not a.same_meaning else old.same_as or (old.digest if text_changed else "")
        lock[r] = Confirmation(page.digest, p.today, by, version, P.terms(page), meant, a.via or "")
    now = p.with_lock(lock, pages)
    for r, (old, _, other_text, later, version) in facts.items():                              # a rule that is over needs no new version for its end, only for another text
        if other_text or later and now.standing(r).word != "ended":
            lock[r] = now.lock[r] = replace(lock[r], version=version + 1, same_as="")
        there = theirs.get(r)                                                                  # another branch has used this number for another text
        if there and there.terms is not None and there.version >= lock[r].version and there.meant != lock[r].meant:
            lock[r] = now.lock[r] = replace(lock[r], version=there.version + 1, same_as="")

    said: list[str] = []
    for r, (old, moved, other_text, later, version) in facts.items():
        page, state, new = pages[r], now.standing(r), lock[r].version
        if state.word == "ended":                                                             # nobody has to compare code with it
            said += [f"{r}: {by} confirms that it is no longer in effect ({state.detail})", *("  " + x for x in remarks(now, r))]
            continue
        said.append(f"{r}{f' version {new}' if new > 1 else ''} confirmed by {by}: {T.clean(page.title)}" + ("" if state.word != "not approved" else f"\n  Its page still says `{state.detail}`, so it binds nobody yet.")
                    + (f"\n  {P.lasts(page)}" if state.word != "not approved" else "")
                    + (f"\n  Dates and replacements{moved.replace(' (', ' ', 1).rstrip(')')}" if moved else ""))
        changed = review.changed_text(p, r) if old and old.digest != (page.whole if old.terms is None else page.digest) and r not in p.twice else []
        said += ["  " + T.clean(x, 5000) for x in [*changed, *(ends(p, now, r) if not old or moved else remarks(now, r))]]
        if page.owner and page.owner.casefold() not in by.casefold() and by.casefold() not in page.owner.casefold():
            said.append(f"  The page names {T.clean(page.owner, 80)} as its owner. Nothing here proves that {by} may speak for them.")
        behind = [x for x in p.by_rule().get(r, []) if max(x.version, 1) < new]
        if new > version and behind:
            said.append(f"  Not compared with this version yet: {', '.join(T.clean(x.place) for x in behind)}. `{p.run} lint` reports this until the comment says `rule: {r}@{new}`.\n"
                        f"  Only the wording changed? Take {L.LOCK} back with `git checkout -- {L.LOCK}` and confirm again with --same-meaning.")
    for path, text in answers.items():
        T.inside(p.root, path).write_text(text, encoding="utf-8", newline="\n")
    write_lock(T.inside(p.root, p.root / L.LOCK), lock)                                        # first the record, then the message
    if deliver.is_set_up(p):
        deliver.sync(Project(a.root, a.today))
    if not a.via:
        said.append("Recorded without a note where the answer can be found. With --via mail:2026-12-20 or --via ticket:SHOP-12 somebody can look it up later.")
    print("\n".join(said))
    return 0
