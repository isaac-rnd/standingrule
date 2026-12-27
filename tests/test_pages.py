from pathlib import Path

import pytest

from standingrule import pages as P


def page(text, name="X-1.md"):
    return P.parse(text, Path(name))


def test_header_line_and_body():
    g = page("# RET-2101: Late returns\n\nStatus: approved | Owner: Service | In effect from: 2026-02-01 | Until: -\n\nThe text.\n")
    assert (g.id, g.title, g.status, g.owner, g.start, g.until, g.body) == ("RET-2101", "Late returns", "approved", "Service", "2026-02-01", "", "The text.")


def test_front_matter_and_decision_record():
    assert page("---\nid: PRI-7\nstatus: accepted\nsuperseded_by: PRI-9\n---\n# Fees\n\nText").replaced_by == "PRI-9"
    g = page("# Use one queue\n\n## Status\n\nSuperseded by [ADR-0009](0009-two.md)\n\n## Context\n\nText", "0007-use-one-queue.md")
    assert (g.id, g.status, g.replaced_by) == ("ADR-0007", "superseded", "ADR-0009")


def test_prose_with_a_colon_is_not_a_header():
    g = page("# A-1: T\n\nNote: the owner decides. Status: this word appears in prose.\n\nMore")
    assert g.status == "" and g.body.startswith("Note:")


@pytest.mark.parametrize("header,word", [
    ("Status: approved", "in effect"), ("Status: draft", "not approved"), ("Status: superseded", "ended"),
    ("Status: approved | Until: 2026-12-26", "ended"), ("Status: approved | Until: 2026-12-27", "in effect"),
    ("Status: approved | In effect from: 2026-12-28", "not yet"), ("Owner: Sales", "unlabelled"), ("Status: approved | Until: 01.02.2026", "ended"),
])
def test_standing(header, word):
    g = page(f"# A-1: T\n\n{header}\n\nText")
    assert P.standing(g, {}, "2026-12-27").word == word


def test_replaced_by_a_page_only_once_that_page_is_in_effect():
    old = page("# A-1: T\n\nStatus: approved\n\nText")
    for header, word in [("Status: approved | Replaces: A-1", "ended"), ("Status: draft | Replaces: A-1", "in effect"),
                         ("Status: approved | Replaces: A-1 | In effect from: 2027-01-01", "in effect")]:
        new = page(f"# A-2: T\n\n{header}\n\nText")
        assert P.standing(old, P.successors({"A-1": old, "A-2": new}), "2026-12-27").word == word


def test_unreadable_header_values_are_reported_not_dropped():
    g = page("# A-1: T\n\nStatus: freigegeben | Until: end of March\n\nText")
    assert len(g.unread) == 2 and "end of March" in g.unread[0] and "freigegeben" in g.unread[1]


def test_digest_ignores_white_space_only():
    a, b, c = (page(f"# A-1: T\n\nStatus: approved\n\n{t}") for t in ("14 days", "14   days\n", "15 days"))
    assert a.digest == b.digest != c.digest


def test_id_from_a_page_cannot_leave_its_folder():
    assert "/" not in page("---\nid: ../../evil\n---\n# T\n\nText").id


def test_same_id_twice_is_reported(tmp_path):
    for n in ("a.md", "b.md"):
        (tmp_path / n).write_text("# A-1: T\n\nText")
    pages, problems = P.load(tmp_path)
    assert len(pages) == 1 and "already used" in problems[0]


def test_a_decision_record_that_mentions_another_replacement_is_not_ended():
    g = page("# T\n\n## Status\n\nAccepted\n\n## Context\n\nThe old way was superseded by ADR-0003.\n", "0007-x.md")
    assert g.status == "accepted" and g.replaced_by == "" and P.standing(g, P.successors({g.id: g})).binding


@pytest.mark.parametrize("header,word", [("Status: approved | In effect from: 2027-02-01", "in effect"), ("Status: draft", "in effect"),
                                         ("Status: approved", "ended"), ("Status: superseded", "ended"), (None, "ended")])
def test_named_successor_counts_once_it_took_effect(header, word):
    old = page("# A-1: T\n\nStatus: approved | Replaced by: A-2\n\nText")
    pages = {"A-1": old} | ({"A-2": page(f"# A-2: T\n\n{header}\n\nText")} if header else {})
    assert P.standing(old, P.successors(pages), "2026-12-27").word == word


@pytest.mark.parametrize("value", ["n/a", "N/A", "None", "-", "nobody", "tbd"])
def test_words_for_nothing(value):
    g = page(f"# A-1: T\n\nStatus: approved | Replaced by: {value}\n\nText")
    assert g.replaced_by == "" and P.standing(g, P.successors({"A-1": g})).binding and not g.unread


def test_unknown_header_fields_stay_in_the_text_and_in_the_digest():
    a, b = (page(f"# A-1: T\n\nStatus: approved | Limit: {x} EUR\n\nText") for x in (50, 90))
    assert "Limit: 50 EUR" in a.body and a.digest != b.digest


def test_file_names_with_a_date_keep_their_name():
    assert [page("# T\n\nText", n).id for n in ("2026-01-02-one.md", "0007-one.md")] == ["2026-01-02-one", "ADR-0007"]


def test_no_text_above_the_header_is_lost():
    g = page("Members have 16 days.\n\nStatus: approved | Owner: Kim\n\nmore text")
    assert "16 days" in g.body and "more text" in g.body
    g = page("# A-1: T\n\n## Scope\n\nStatus: approved\n\nText")
    assert g.status == "approved" and "## Scope" in g.body


@pytest.mark.parametrize("line,status", [("Accepted 2024-01-05", "accepted"), ("**Accepted**", "accepted"), ("**Superseded** by [ADR-0009](x.md)", "superseded"),
                                         ("Accepted (v2)", "accepted"), ("In review", "in review")])
def test_ways_to_write_a_status(line, status):
    assert page(f"# T\n\n## Status\n\n{line}\n\n## Context\n\nText").status == status
    assert page(f"# T\n\nStatus: {line}\n\nText").status == status


def test_a_status_that_cannot_be_read_is_reported():
    assert page("# T\n\n## Status\n\nsee the wiki\n\n## Context").unread


def test_successor_written_as_a_link():
    assert page("# A-1: T\n\nStatus: approved | Replaced by: [RET-1](RET-1.md)\n\nText").replaced_by == "RET-1"


@pytest.mark.parametrize("ref", ["0007", "0007-use-one-queue", "ADR-0007"])
def test_decision_records_are_replaced_by_number_or_file_name(ref):
    old = page("# Use one queue\n\nStatus: accepted\n\nText", "0007-use-one-queue.md")
    new = page(f"# Use two\n\nStatus: accepted | Replaces: {ref}\n\nText", "0009-use-two.md")
    assert P.standing(old, P.successors({old.id: old, new.id: new}), "2026-12-27").word == "ended"


HEAD = "Status: approved | Owner: Sales"


@pytest.mark.parametrize("header", [
    f"{HEAD}\nUnit: Checkout | Risk: high\nUntil: 2026-11-30", f"Unit: Checkout | Risk: high\n{HEAD}\nUntil: 2026-11-30", f"Unit: Checkout\n\n{HEAD} | Until: 2026-11-30",
    f"{HEAD}\nBacked-by: law\nApplies to (who): consumers\nUntil: 2026-11-30", f"{HEAD} | Reason: {'the ferry runs only every second day ' * 12}| Until: 2026-11-30",
    f"{HEAD}\nPrüfen: später\n**Until:** 2026-11-30"])
def test_fields_the_tool_does_not_know_hide_no_date(header):
    g = page(f"# A-1: T\n\n{header}\n\nThe fee is 3 euros.")
    assert (g.status, g.owner, g.until, g.unread) == ("approved", "Sales", "2026-11-30", ())
    assert P.standing(g, {}, "2026-12-27").word == "ended" and "The fee is 3 euros." in g.body
    for own in ("Checkout", "Backed-by: law", "ferry", "später"):
        assert (own in header) == (own in g.body)
    assert g.body.startswith("The fee is 3 euros.")                                                       # a long list of fields never pushes the rule out of what agents get


@pytest.mark.parametrize("text", ["The fee is 3 euros.\n\nUntil: 2026-11-30", "The fee is 3 euros.\nStatus: superseded", "Example: an order of 2 May\n\nUntil: 2026-11-30 | Note: x", "Text.\n\nReplaced by: RET-9"])
def test_a_date_below_the_text_is_reported(text):
    g = page(f"# A-1: T\n\n{HEAD}\n\n{text}")
    assert g.until == "" and len(g.unread) == 1 and "stands below the text" in g.unread[0] and text in g.body


@pytest.mark.parametrize("text", ["## Example\n\nUntil: 2026-11-30", "```\nStatus: ended\n```", "Status: shipped orders count too.", f"Text.\n\n{HEAD}"])
def test_text_that_only_looks_like_a_field_is_not_reported(text):
    g = page(f"# A-1: T\n\n{HEAD}\n\n{text}")
    assert g.unread == () and g.status == "approved" and g.until == ""
