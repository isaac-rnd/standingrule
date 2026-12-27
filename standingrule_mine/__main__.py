"""Command line: python3 standingrule-mine.pyz LOG.csv. Works offline and sends nothing anywhere."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from standingrule_mine import search as M


def run(a: argparse.Namespace) -> int:
    log = M.read(Path(a.log), a.system, a.final, a.person, a.date, a.together)
    found = M.mine(log)
    overrides = sum(r[log.system] != r[log.final] for r in log.rows)
    test = M.self_test(log) if a.self_test and a.format == "json" else []
    if a.format == "json":
        print(json.dumps({"cases": len(log.rows), "overrides": overrides, "columns": list(log.columns), "notes": log.notes, "self_test": test, "questions": found}, indent=1, default=str))
        return 0
    print(f"Read {len(log.rows)} cases, {overrides} decided differently by staff. Looked at: {', '.join(log.columns)}.")
    for n in log.notes:
        print(" ", n)
    print()
    for i, r in enumerate(found, 1):
        print(f"{i}. {M.question(r)}\n")
    if not found:
        print("No group of cases stands out. That is not proof that there are no unwritten rules.")
    if a.self_test:
        test = M.self_test(log)
        if not test:
            print("Self-test: this log is too small or too uniform to plant rules in it.")
    for size, got, planted in test:
        print(f"  invented test rules with about {size} cases: {got} of {planted} found")
    if test:
        print("  Real rules can have shapes these do not, so expect less than this.")
    elif not a.self_test:
        print("To see how small a rule this log can reveal, repeat with --self-test.")
    print("Every line is a question for the owner of the process. A frequent override can be a rule, a habit, a favour, a mistake or fraud.")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="standingrule-mine", description="Questions about unwritten rules, from a log of what staff decided. The log contains decisions of real people: clear its use with whoever is responsible for data protection first.")
    p.add_argument("log", help="CSV with the system's result, the final result and columns that describe a case")
    p.add_argument("--system", default="system_result", help="column with the system's result")
    p.add_argument("--final", default="final_result", help="column with the final result")
    p.add_argument("--person", help="column with the member of staff")
    p.add_argument("--date", help="column with the date of the decision")
    p.add_argument("--together", help="column that rows decided together have in common, such as the order number")
    p.add_argument("--self-test", action="store_true", help="plant invented rules in a copy and report how many are found")
    p.add_argument("--format", choices=["text", "json"], default="text")
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        return run(parser().parse_args(argv))
    except (OSError, ValueError, csv.Error) as e:
        print(f"standingrule-mine: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
