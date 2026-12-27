"""Random months in the life of a repository. Nobody edits the files for agents by hand, so standingrule must never say that somebody did."""
import contextlib
import datetime as dt
import io
import random

import pytest

from standingrule import cli, deliver
from standingrule import pages as P
from standingrule.project import Project

IDS = ["RET-1", "RET-2", "FEE-3"]
TEXTS = ["Everybody has 14 days.", "Everybody has 21 days!", "- Islands: *16* days\n- all others: 14\n\n| Zone | Days |\n| --- | --- |\n| 7 | 5 * 3 |", "Long text about returns, + 5 days. " * 60, "> quoted\n\n    code\n\n1. first", "Owner: nobody knows"]


def run(repo, today, *args):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
        status = cli.main(["--root", str(repo.root), "--today", today, *args])
    return status, out.getvalue()


def header(r, day):
    near = lambda: (day + dt.timedelta(days=r.randint(-40, 60))).isoformat()
    parts = [r.choice(["Status: approved", "Status: approved", "Status: draft", "Status: withdrawn", "Status: something else", ""]), r.choice(["Owner: Service", ""]),
             r.choice(["", "", f"In effect from: {near()}"]), r.choice(["", "", f"Until: {near()}"]), r.choice(["", "", f"Replaces: {r.choice(IDS)}"]),
             r.choice(["", "", "", f"Replaced by: {r.choice(IDS)}"]), r.choice(["", "", f"Still governs: orders before {near()}"])]
    return " | ".join(x for x in parts if x)


@pytest.mark.parametrize("seed", range(40))
def test_a_random_history(repo, seed):
    r, day = random.Random(seed), dt.date(2026, 1, 1)
    place = {i: f"records/{i}.md" for i in IDS}
    links = {}

    def page(i):
        (repo.root / place[i]).unlink(missing_ok=True)
        place[i] = r.choice([f"records/{i}.md", f"records/{i}.md", f"records/old/{i}.md"])
        repo.write(place[i], f"# {i}: {r.choice(['Return period', 'Return *period* | all'])}\n\n{header(r, day)}\n\n{r.choice(TEXTS)}\n")

    for i in IDS:
        page(i)
    repo.write("app.py", "# rule: RET-1\nx = 1\n# rule: RET-2\ny = 1\n")
    run(repo, day.isoformat(), "init", "--no-workflow")
    for _ in range(25):
        step, i = r.choice(["page", "confirm", "confirm", "sync", "days", "days", "link", "gone"]), r.choice(IDS)
        if step == "page" or step == "gone" and r.random() < 0.7:
            page(i)
        elif step == "gone":
            (repo.root / place[i]).unlink(missing_ok=True)
        elif step == "confirm":
            run(repo, day.isoformat(), "confirm", *r.sample(IDS, r.randint(1, 2)), "--by", "Kim", *r.choice([[], ["--same-meaning"]]))
        elif step == "sync":
            run(repo, day.isoformat(), "sync")
        elif step == "days":
            day += dt.timedelta(days=r.randint(1, 30))
        else:
            links[r.choice(["a.py", "My App/b (1).py", "c/[id]/d.py"])] = r.sample(IDS, 2)
            for name, rules in links.items():
                repo.write(name, "".join(f"# rule: {x}@{r.randint(1, 3)}\nz = 1\n" for x in rules))
        p = Project(repo.root, day.isoformat())
        false = [x for x in deliver.check(p)[0] if deliver.announced(p, deliver.rule_of(x))]                    # without page and confirmation nothing explains a file, so it has to go
        assert not false, (step, i, false, [(repo.root / x).read_text() for x in false[:1]])
        assert run(repo, day.isoformat(), "lint")[0] in (0, 1) and run(repo, day.isoformat(), "report")[0] == 0
        for g in p.pages.values():
            again = P.parse(P.write(g), g.path)
            assert (again.digest, P.terms(again), again.id, again.title) == (g.digest, P.terms(g), g.id, g.title)
        if step == "sync":
            assert deliver.check(p) == ([], []) and deliver.outdated(p) == []
