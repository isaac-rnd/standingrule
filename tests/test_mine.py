import random

import pytest

from standingrule_mine import search as M
from standingrule_mine.stats import log_tail


def log(n=1500, person="clerk", german=False, rule=True, seed=4):
    g, rows = random.Random(seed), []
    for i in range(n):
        amount, kind, who = g.uniform(5, 300), g.choice(["toys", "tools", "food"]), f"C{g.randrange(9)}"
        r = {"case_id": f"R{i}", "date": f"2026-{g.randint(1, 12):02d}-{g.randint(1, 28):02d}", person: who, "group": kind, "amount": f"{amount:.2f}", "system_result": "accept", "final_result": "accept"}
        if (rule and kind == "toys" and amount < 60 and g.random() < .9) or g.random() < .03:
            r["final_result"] = "refuse"
        if german:
            y, m, d = r["date"].split("-")
            r["date"], r["amount"] = f"{d}.{m}.{y}", r["amount"].replace(".", ",") + " €"
        rows.append(r)
    return rows


def rules(rows, **kw):
    found = M.mine(M.prepare(rows, **kw))
    return [(sorted(c[0] for c in r["conditions"]), r["final_result"], r["warning"]) for r in found]


def test_exact_tail():
    assert log_tail(10, 5, 5, 5) == pytest.approx(__import__("math").log(1 / 252))
    assert log_tail(10, 5, 5, 0) == pytest.approx(0, abs=1e-12) and log_tail(10, 2, 5, 3) == float("-inf")


def test_finds_the_rule_and_nothing_else():
    assert rules(log()) == [(["amount", "group"], "refuse", None)] and rules(log(rule=False)) == []


def test_german_numbers_and_dates():
    assert rules(log(german=True)) == rules(log())
    assert M.prepare(log(german=True)).when == "date"


@pytest.mark.parametrize("text,value", [("12.5", 12.5), ("1,234.50", 1234.5), ("$ 9", 9), ("1,234", 1234), ("-3", -3), ("abc", None), ("", None), ("2026-01-02", None)])
def test_number(text, value):
    assert M.number(text) == value


@pytest.mark.parametrize("cells,values,certain", [
    (["950,00", "1.234", "1.234,50 €"], [950, 1234, 1234.5], True), (["950.00", "1,234", "1,234.50"], [950, 1234, 1234.5], True),
    (["0,750", "12,5"], [0.75, 12.5], True), (["1.234.567", "1.234"], [1234567, 1234], True), (["7", "12"], [7, 12], True),
    (["1.234", "2.500"], [1.234, 2.5], False),
])
def test_the_decimal_sign_is_decided_per_column(cells, values, certain):
    sign, sure = M.decimal_sign(cells)
    assert [M.number(c, sign) for c in cells] == values and sure is certain


def test_open_cases_are_left_out_and_counted():
    rows = log()
    pending = [dict(r, case_id=f"P{i}", final_result="") for i, r in enumerate(rows[:400])]
    source = M.prepare(rows + pending)
    assert len(source.rows) == len(rows) and any("Left out: 400" in n for n in source.notes) and rules(rows + pending) == rules(rows)


def test_one_persons_habit_with_two_members_of_staff():
    rows = log(rule=False)
    for i, r in enumerate(rows):
        r["clerk"] = "Ann" if i % 2 else "Bob"
        r["zone"] = "a" if i % 10 in (1, 3, 5, 6) else "b"
        if r["zone"] == "a" and r["clerk"] == "Ann":
            r["final_result"] = "refuse"
    assert [w for *_, w in rules(rows)] == ["person"]
    assert any("decided by the same person" in n for n in M.prepare([dict(r, clerk="Ann" if i % 9 else "Bob") for i, r in enumerate(rows)]).notes)


def test_one_blank_cell_does_not_lose_a_column():
    rows = log()
    rows[7]["amount"] = ""
    source = M.prepare(rows)
    assert "amount" in source.columns and any("Partly used: amount" in n for n in source.notes)
    assert rules(rows) == rules(log())


def test_checks_that_are_off_are_announced():
    rows = [{k: v for k, v in r.items() if k != "date"} for r in log(person="wer")]
    notes = " ".join(M.prepare(rows).notes)
    assert "Off: check for practices that ended" in notes and "Off: check for one person's habit" in notes


def test_one_persons_habit_is_marked():
    rows = log(rule=False)
    for r in rows:                                    # C3 handles most cases from the islands and refuses them
        r["region"] = "islands" if r["clerk"] == "C3" or (r["clerk"] == "C4" and r["group"] == "food") else "mainland"
        if r["clerk"] == "C3":
            r["final_result"] = "refuse"
    assert [w for *_, w in rules(rows)] == ["person"] and M.prepare(rows).person == "clerk"


def test_a_habit_the_colleagues_do_not_share_raises_no_question():
    rows = log(rule=False)
    for r in rows:
        if r["clerk"] == "C3" and r["group"] == "tools":
            r["final_result"] = "refuse"
    assert rules(rows) == []


def test_lines_of_one_order_count_once():
    g, rows = random.Random(1), log(n=300, rule=False)
    many = [dict(r, order_no=f"O{i}", case_id=f"R{i}-{j}") for i, r in enumerate(rows) for j in range(g.randint(1, 10))]
    source = M.prepare(many)
    assert source.together == "order_no" and M.mine(source) == []


def test_command_line(repo, capsys):
    import csv

    from standingrule_mine.__main__ import main
    rows = log()
    with open(repo.root / "log.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    status, out = main([str(repo.root / "log.csv"), "--self-test"]), capsys.readouterr().out
    assert status == 0 and "Is this a rule, a mistake" in out and "invented test rules" in out
    assert main([str(repo.root / "log.csv"), "--final", "nope"]) == 2


@pytest.mark.parametrize("column", ["order_value", "claim_amount", "policyLimit"])
def test_a_measure_is_not_taken_for_a_number_that_groups_rows(column):
    rows = [{column if k == "amount" else k: v for k, v in r.items()} for r in log()]
    source = M.prepare(rows)
    assert source.together is None and column in source.columns and rules(rows)


@pytest.mark.parametrize("column,taken", [("order_no", True), ("OrderNumber", True), ("customer", True), ("order_value", False)])
def test_columns_that_group_rows(column, taken):
    rows = [dict(r, **{column: f"X{i // 3}"}) for i, r in enumerate(log())]
    assert (M.prepare(rows).together == column) is taken


def test_an_amount_that_never_repeats_is_not_the_case_number():
    rows = [dict({k: v for k, v in r.items() if k not in ("case_id", "amount")}, paid_amount=f"{float(r['amount']) + i / 1e6:.6f}") for i, r in enumerate(log())]
    source = M.prepare(rows)
    assert source.case is None and "paid_amount" in source.columns and rules(rows)


def test_self_test_on_tiny_logs():
    rows = [{"case_id": str(i), "kind": "ab"[i % 2], "system_result": "yes", "final_result": "yes"} for i in range(20)]
    assert isinstance(M.self_test(M.prepare(rows)), list)
    assert M.self_test(M.prepare([dict(r, kind="a") for r in rows])) == []
    with pytest.raises(ValueError, match="no row has both"):
        M.prepare([dict(r, final_result="") for r in rows])


def test_examples_name_the_row_in_the_file():
    rows = [{k: v for k, v in r.items() if k != "case_id"} for r in log()]
    rows = [dict(rows[0], final_result="")] * 3 + rows
    found = M.mine(M.prepare(rows))[0]
    first = rows[int(found["examples"][0].split()[1]) - 2]
    assert first["group"] == "toys" and float(first["amount"]) < 60 and first["final_result"] == "refuse"
