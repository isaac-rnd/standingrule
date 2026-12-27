"""Find rules nobody wrote down: groups of cases in which staff keep overruling the system.

Reads a decision log with the system's result and the final result. Plain subgroup search, no model. Every result is a question
for the owner of the process, never a rule: a frequent override can also be a habit, a favour, a mistake or fraud.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import dataclass, field
from itertools import combinations
from math import exp, log, prod
from pathlib import Path
from random import Random

from standingrule_mine.stats import log_tail

PEOPLE = ("clerk", "agent", "employee", "user", "staff", "handled_by", "handler", "decided_by", "operator", "adjuster", "reviewer", "approver")
MOST_VALUES = 40                       # a text column with more different values is treated as free text or an id
NUMBERED = {"id", "no", "nr", "num", "number", "key", "ref", "case", "ticket"}                   # parts of a column name that say "identifier"
THINGS = {"order", "customer", "client", "account", "claim", "contract", "policy", "member", "invoice", "shipment", "basket"}
CHANCE = 0.05                          # chance of at least one false question in a log without any rule
LEAST = 4                              # overrides


@dataclass
class Log:
    rows: list[dict[str, str]]
    system: str
    final: str
    case: str | None
    person: str | None
    when: str | None
    together: str | None = None                                  # cases with the same value were decided together
    lines: list[int] = field(default_factory=list)               # where each row stands in the file, as a spreadsheet counts
    dates: list[str] | None = None                               # ISO, in row order
    columns: dict[str, list] = field(default_factory=dict)       # usable columns; numbers or text
    notes: list[str] = field(default_factory=list)               # how the log was read, and what was not used or is switched off


def _parts(column: str) -> set[str]:
    """{'order', 'no'} from 'order_no', 'OrderNo' or 'order no'."""
    return set(re.sub(r"([a-z])([A-Z])", r"\1 \2", column).replace("_", " ").replace("-", " ").replace(".", " ").lower().split())


def _digits(text: str) -> str:
    """'1.234,50' from '1.234,50 €'; empty when the text is no number."""
    t = re.sub(r"[^\d,.\-]", "", text) if re.fullmatch(r"\s*[€$£]?\s*-?[\d.,\s]+\s*(?:€|\$|£|%|EUR|USD|GBP)?\s*", text) else ""
    return t if re.search(r"\d", t) else ""


def decimal_sign(values: list[str]) -> tuple[str, bool]:
    """Decide once per column whether '.' or ',' marks decimals, and say whether the column leaves no doubt."""
    votes, doubtful = {".": 0, ",": 0}, False
    for t in filter(None, map(_digits, values)):
        for sign, other in ((".", ","), (",", ".")):
            if sign not in t:
                continue
            if t.count(sign) > 1:                                             # 1.234.567
                votes[other] += 1
            elif other in t:                                                  # 1.234,50
                votes[sign if t.rfind(sign) > t.rfind(other) else other] += 1
            elif re.fullmatch(rf"-?[1-9]\d{{0,2}}{re.escape(sign)}\d{{3}}", t):   # 1.234: could be either
                doubtful = True
            else:                                                             # 12.5 or 0.750
                votes[sign] += 1
    if votes["."] == votes[","]:
        return ".", not doubtful and not votes["."]
    return max(votes, key=votes.get), min(votes.values()) == 0


def number(text: str, decimal: str = ".") -> float | None:
    """1234.5 from '1.234,50 €' when ',' marks decimals, or from '$1,234.50' when '.' does."""
    t = _digits(text).replace("," if decimal == "." else ".", "").replace(decimal, ".")
    try:
        return float(t)
    except ValueError:
        return None


def day(text: str) -> str | None:
    for form in ("%Y-%m-%d", "%d.%m.%Y", "%Y/%m/%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(text.strip()[:10], form).date().isoformat()
        except ValueError:
            pass
    return None


def read(path: Path, system: str = "system_result", final: str = "final_result", person: str | None = None, when: str | None = None,
         together: str | None = None) -> Log:
    csv.field_size_limit(100_000_000)
    with open(path, newline="", encoding="utf-8-sig") as f:
        head = f.read(8192)
        f.seek(0)
        delimiter = max(",;\t", key=head.split("\n")[0].count)
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k is not None} for r in csv.DictReader(f, delimiter=delimiter)]
    return prepare(rows, system, final, person, when, together)


def prepare(rows: list[dict[str, str]], system: str = "system_result", final: str = "final_result", person: str | None = None, when: str | None = None,
            together: str | None = None) -> Log:
    if not rows:
        raise ValueError("the log has no rows")
    names = list(rows[0])
    for c in (system, final, person, when, together):
        if c and c not in names:
            raise ValueError(f"no column '{c}'; the log has: {', '.join(names)}")
    everything = len(rows)
    lines = [i for i, r in enumerate(rows, 2) if r[system] and r[final]]      # open cases are not decisions
    rows = [r for r in rows if r[system] and r[final]]
    if not rows:
        raise ValueError(f"no row has both '{system}' and '{final}'")
    distinct = {c: len({r[c] for r in rows}) for c in names}
    case = next((c for c in names if c not in (system, final) and distinct[c] == len(rows) and _parts(c) & NUMBERED), None)
    person = person or next((c for c in names if c.lower() in PEOPLE), None)
    if not together:                                         # a number that repeats, such as the order a line belongs to
        together = next((c for c in names if c not in (system, final, case, person, when) and MOST_VALUES < distinct[c] < len(rows)
                         and _parts(c) & THINGS and _parts(c) <= THINGS | NUMBERED), None)       # order_no and customer, not order_value
    out = Log(rows, system, final, case, person, when, together, lines)

    if len(rows) < everything:
        out.notes.append(f"Left out: {everything - len(rows)} rows without a result of the system or without a final result")
    parsed = {c: [day(r[c]) for r in rows] for c in names if c not in (system, final, case, person)}
    if not when:
        dated = [c for c, v in parsed.items() if sum(x is not None for x in v) > 0.95 * len(rows)]
        out.when = when = next((c for c in dated if re.search(r"(?i)decid|date|day|created|time", c)), dated[0] if dated else None)
    if when:
        good = [d for d in parsed.get(when, []) if d]
        if len(good) < 0.95 * len(rows):
            out.notes.append(f"Off: check for practices that ended ('{when}' is not a date I can read)")
        else:
            out.dates = [d or "" for d in parsed[when]]
    else:
        out.notes.append("Off: check for practices that ended (no date column found; name it with --date)")
    if not person:
        out.notes.append("Off: check for one person's habit (no staff column found; name it with --person)")
    elif max(shares := [sum(r[person] == who for r in rows) / len(rows) for who in {r[person] for r in rows}]) > 2 / 3:
        out.notes.append(f"Off: check for one person's habit ({max(shares):.0%} of all cases were decided by the same person)")

    if case:
        out.notes.append(f"Case number: {case}")
    if together:
        out.notes.append(f"Counted per {together}: its {distinct[together]} values are the independent cases, not the {len(rows)} rows")
    else:
        out.notes.append("Every row counts as an independent decision. If several rows are decided together, name what they share with --together")

    for c in names:
        if c in (system, final, case, person, when, together):
            continue
        values = [r[c] for r in rows]
        filled = [v for v in values if v]
        sign, certain = decimal_sign(filled)
        numbers = [number(v, sign) for v in filled]
        if not filled or distinct[c] == 1:
            out.notes.append(f"Not used: {c} (always the same)")
        elif sum(x is not None for x in numbers) >= 0.95 * len(filled) and len(set(numbers)) > 12:
            column = [number(v, sign) if v else None for v in values]
            if not certain:
                out.notes.append(f"Doubtful: {c} (read '{sign}' as the decimal sign; check the limits in the questions)")
            out.columns[c] = column
            lost = sum(x is None for x in column)
            if lost:
                out.notes.append(f"Partly used: {c} ({lost} of {len(rows)} cases have no readable number)")
        elif distinct[c] <= MOST_VALUES:
            out.columns[c] = values
        else:
            out.notes.append(f"Not used: {c} ({distinct[c]} different values, looks like free text or an id)")
    return out


Condition = tuple[str, str, object]           # column, one of = < >=, value


def conditions(columns: dict[str, list]) -> list[tuple[Condition, int]]:
    """Every single condition, with the cases it covers as a bit mask."""
    out = []
    for c, values in columns.items():
        if any(isinstance(v, float) for v in values):
            known = sorted(v for v in values if v is not None)
            cuts = {known[len(known) * q // 40] for q in range(1, 40)}
            cuts |= {float(x) for x in (7, 14, 21, 28, 30, 45, 60, 90, 25, 50, 75, 100, 150, 200, 250, 300, 500, 1000)}
            for x in sorted(x for x in cuts if known[0] < x <= known[-1]):
                out.append(((c, ">=", x), _mask(v is not None and v >= x for v in values)))
                out.append(((c, "<", x), _mask(v is not None and v < x for v in values)))
        else:
            out += [((c, "=", v), _mask(x == v for x in values)) for v in sorted(set(values))]
    return out


def _mask(flags) -> int:
    return int("".join("1" if f else "0" for f in flags)[::-1] or "0", 2)


def expressible(single: list[tuple[Condition, int]], depth: int) -> int:
    """How many groups the search could have reported. The price for looking everywhere."""
    slots: dict[tuple[str, str], int] = {}
    for (c, op, _), _m in single:
        slots[c, op] = slots.get((c, op), 0) + 1
    return sum(prod(slots[s] for s in combo) for d in range(1, depth + 1) for combo in combinations(slots, d))


def _units(source: Log):
    """Count independent decisions under a mask: rows, or distinct orders, customers and so on."""
    if not source.together:
        return int.bit_count
    ids: dict[str, int] = {}
    owner = [ids.setdefault(r[source.together] or f"row {i}", len(ids)) for i, r in enumerate(source.rows)]

    def count(m: int) -> int:
        seen = set()
        while m:
            low = m & -m
            seen.add(owner[low.bit_length() - 1])
            m ^= low
        return len(seen)
    return count


def gain(k: int, n: int, p: float) -> float:
    """Evidence that k overrides in n cases are more than the usual share p (log-likelihood ratio)."""
    if n == 0 or k / n <= p:
        return 0.0
    q = k / n
    return k * log(q / p) + ((n - k) * log((1 - q) / (1 - p)) if k < n else 0.0)


def mine(source: Log, limit: int = 15, width: int = 40, depth: int = 3, least: int = LEAST, chance: float = CHANCE) -> list[dict]:
    rows, single = source.rows, conditions(source.columns)
    results: list[dict] = []
    verdicts = sorted({r[source.final] for r in rows if r[source.final]})
    unit = _units(source)
    budget = log(chance / max(1, len(verdicts)) / max(1, expressible(single, depth)))
    for verdict in verdicts:
        open_ = _mask(r[source.system] != verdict for r in rows)                             # only cases the system decided the other way
        hits = _mask(r[source.system] != verdict and r[source.final] == verdict for r in rows)
        for _ in range(limit):
            total, overrides = open_.bit_count(), hits.bit_count()
            units, units_over = unit(open_), unit(hits)                                      # independent decisions, for the test of chance
            if overrides < least:
                break
            usual = max(overrides / total, 1 / total)
            if usual >= 0.95:
                break
            beam: list[tuple[tuple[Condition, ...], int]] = [((), open_)]
            best: tuple[float, tuple[Condition, ...], int] | None = None
            for _depth in range(depth):
                nxt: dict[tuple[Condition, ...], tuple[float, int]] = {}
                for conds, m in beam:
                    taken = {(c[0], c[1]) for c in conds}
                    for a, am in single:
                        if (a[0], a[1]) in taken:
                            continue
                        mm = m & am
                        k = (mm & hits).bit_count()
                        if k < least:
                            continue
                        key = tuple(sorted((*conds, a), key=str))
                        if key not in nxt:                                                   # each condition has to earn its place
                            nxt[key] = (gain(k, mm.bit_count(), usual) - 3.0 * len(key), mm)
                if not nxt:
                    break
                for key, (g, m) in nxt.items():
                    n, k = m.bit_count(), (m & hits).bit_count()
                    if (best is None or g > best[0]) and 2 * k >= n and unit(m & hits) >= least and log_tail(units, units_over, unit(m), unit(m & hits)) <= budget:
                        best = (g, key, m)                                                   # a rule is what staff usually do
                beam = [(key, m) for key, (_, m) in sorted(nxt.items(), key=lambda x: -x[1][0])[:width]]
            if best is None:
                break
            _, conds, group = best
            lp = log_tail(units, units_over, unit(group), unit(group & hits)) - (budget - log(chance))
            results.append(_result(source, verdict, conds, group, hits, overrides / total, lp))
            open_ &= ~group
            hits &= ~group
    return sorted(results, key=lambda r: r["log_chance"])[:limit]


def _result(source: Log, verdict: str, conds, group: int, hits: int, usual: float, lp: float) -> dict:
    rows = source.rows
    followed = [i for i in range(len(rows)) if (group & hits) >> i & 1]
    refused = [i for i in range(len(rows)) if (group & ~hits) >> i & 1]
    name = lambda i: rows[i][source.case] if source.case else f"row {source.lines[i]}"
    return {"conditions": [list(c) for c in conds], "final_result": verdict, "overridden": len(followed), "cases": group.bit_count(),
            "usual_rate": round(usual, 3), "chance": min(1.0, exp(max(lp, -700))), "log_chance": lp,
            "warning": _warning(source, followed), "examples": [name(i) for i in followed[:3]], "not_followed": [name(i) for i in refused[:3]]}


def _warning(source: Log, followed: list[int]) -> str | None:
    if source.person:
        by: dict[str, int] = {}
        for i in followed:
            who = source.rows[i][source.person]
            by[who] = by.get(who, 0) + 1
        who = max(by, key=by.get)
        share, usual = by[who] / len(followed), sum(r[source.person] == who for r in source.rows) / len(source.rows)
        if len(followed) >= 4 and share >= 0.6 and (share >= 1.5 * usual or len({r[source.person] for r in source.rows}) > 2):
            return "person"
    if source.dates:
        mine_, every = sorted(source.dates[i] for i in followed), sorted(d for d in source.dates if d)
        low, high = mine_[int(len(mine_) * .1)], mine_[int((len(mine_) - 1) * .9)]
        if len(followed) >= 8 and sum(low <= d <= high for d in every) < .25 * len(every):
            return "ended"
    return None


def say(conds) -> str:
    def one(c, op, v):
        v = f"{v:g}" if isinstance(v, float) else (v or "empty")
        return f"{c.replace('_', ' ')} is {'at least ' if op == '>=' else 'below ' if op == '<' else ''}{v}"
    return " and ".join(one(*c) for c in conds)


def question(r: dict) -> str:
    note = {"person": " Most of these were decided by one person.", "ended": " They all fall in a short period."}.get(r["warning"], "")
    against = f" Not followed: {', '.join(r['not_followed'])}." if r["not_followed"] else ""
    return (f"When {say(r['conditions'])}, staff chose \"{r['final_result']}\" in {r['overridden']} of {r['cases']} cases although the system said otherwise; "
            f"usually they do so in {r['usual_rate']:.0%}. Examples: {', '.join(r['examples'])}.{against}{note} Is this a rule, a mistake, or something that has ended?")


def self_test(source: Log, sizes=(40, 20, 10, 5), repeats: int = 4, seed: int = 1) -> list[tuple[int, int, int]]:
    """Plant invented rules in a copy of this log and count how many come back: (cases per rule, found, planted)."""
    rng = Random(seed)
    single = conditions(source.columns)
    if not single or not any(r[source.final] for r in source.rows):
        return []
    tally = {s: [0, 0] for s in sizes}
    verdicts = sorted({r[source.final] for r in source.rows if r[source.final]})
    for _ in range(repeats):
        rows = [dict(r) for r in source.rows]
        planted = []
        used = 0
        for size in sizes:
            for _try in range(400):
                verdict = rng.choice(verdicts)
                conds = rng.sample(single, min(len(single), rng.choice((1, 2, 2, 3))))
                if len({c[0][0] for c in conds}) < len(conds):
                    continue
                m = _mask(r[source.system] != verdict and r[source.final] != verdict for r in rows)
                for _c, cm in conds:
                    m &= cm
                if 0.75 * size <= m.bit_count() <= 1.25 * size and not m & used:
                    ids = [i for i in range(len(rows)) if m >> i & 1]
                    for i in ids:
                        if rng.random() < 0.9:
                            rows[i][source.final] = verdict
                    used |= m
                    planted.append((size, verdict, m))
                    break
        copy = Log(rows, source.system, source.final, source.case, source.person, source.when, source.together, source.lines, source.dates, source.columns)
        found = []
        for r in mine(copy, limit=40):
            m = _mask(x[source.system] != r["final_result"] for x in rows)
            for c, cm in single:
                if list(c) in r["conditions"]:
                    m &= cm
            found.append((r["final_result"], m))
        for size, verdict, m in planted:
            tally[size][1] += 1
            tally[size][0] += any(v == verdict and (m & f).bit_count() >= 0.7 * (m | f).bit_count() for v, f in found)
    return [(s, a, b) for s, (a, b) in tally.items() if b]
