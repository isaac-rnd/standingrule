"""Optional: is the name in rules.lock backed by that person's approval on GitHub? Reads a file with the reviews of the pull request and fetches nothing.

`rules.json` on the main branch says which account belongs to whom: {"pages": "records", "people": {"Kim Berg": "kimberg"}}. For somebody without an
account it can name a person who vouches for them, or several. A pull request cannot give itself rights, because its own rules.json is not read.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from standingrule import text as T
from standingrule.history import before, changed_lines, rules_before
from standingrule.project import CONFIG, Project, Rules


def approved(text: str) -> dict[str, str]:
    """Account -> commit it approved, for everybody whose last word is an approval. `text` is what GitHub's list of reviews returns, one page or several."""
    rows, rest, read = [], text.strip(), json.JSONDecoder()
    try:
        while rest:
            page, end = read.raw_decode(rest)
            rows += [x for part in page for x in (part if isinstance(part, list) else [part])]
            rest = rest[end:].strip()
        said = [(str(x["user"]["login"] if x["user"] else ""), x["state"], str(x["commit_id"])) for x in rows]      # a deleted account has no user
        if not all(re.fullmatch(r"[0-9a-f]{40,64}", commit) for _, state, commit in said if state == "APPROVED"):      # it goes to Git
            raise ValueError
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("the file for --reviews does not hold the reviews of a pull request as GitHub returns them") from None
    last = {}
    for who, state, commit in said:                                                            # oldest first; a comment takes nothing back
        if state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            last[who.lower()] = commit if state == "APPROVED" else ""
    return {who: commit for who, commit in last.items() if who and commit}


def _people(root: Path, base: str) -> dict[str, list[str]]:
    try:
        said = json.loads(before(root, base, CONFIG) or "{}").get("people", {})
        return {_name(k): [x.removeprefix("@").lower() for x in (v if isinstance(v, list) else [v])] for k, v in said.items()}      # anything but a text fails here
    except (ValueError, AttributeError, RecursionError):
        raise ValueError(f'"people" in {CONFIG} on the main branch has to look like {{"Kim Berg": "account-on-github"}}') from None


def _name(name: str) -> str:
    return " ".join(name.split()).casefold()


def missing(p: Project, was: Rules, base: str, reviews: str) -> list[tuple[str, str]]:
    """Confirmations of this change that nobody entitled has approved, each with the reason."""
    new = [r for r, c in sorted(p.recorded.items()) if c != was.recorded.get(r) and p.lock[r] != was.lock.get(r)]      # another format is no new confirmation
    if not new:
        return []
    people, given, out, states = _people(p.root, base), approved(reviews), [], {}
    for rule in new:
        by, accounts = T.clean(p.lock[rule].by, 60), people.get(_name(p.lock[rule].by), [])
        if not accounts:
            out.append((rule, f"{CONFIG} on the main branch does not say which account on GitHub belongs to {by}. Add it under \"people\" in a pull request of its own"))
            continue
        commits = {given[x] for x in accounts if x in given}
        for commit in commits - set(states):
            try:
                states[commit] = rules_before(p, commit, changed_lines(p.root, commit))[0]
            except ValueError:                                                                 # replaced by a later push, so nobody can say what was approved
                states[commit] = None
        if not any((then := states[x]) and then.lock.get(rule) == p.lock[rule] and then.confirmed(rule) for x in commits):
            who = " or ".join("@" + T.clean(x, 40) for x in accounts)
            out.append((rule, f"{by} is said to have confirmed {rule}, but {who} " + ("approved an earlier state in which the page or this line was different. Ask for another approval" if commits else "has not approved this pull request")))
    return out
