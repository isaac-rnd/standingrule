"""The reader for HTML that both programs use."""
import random
import re
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest

from standingrule import convert
from standingrule.markup import Reader

ROOT = Path(__file__).resolve().parent.parent
WHOLE = ["<p>", "</p>", "<P class='x y'>", '<a href="https://x/?a=1&amp;b=2">', "</a>", "<br/>", "<br />", "<br>", "text ", "ä 3 < 5 ", "a & b &amp; c &lt;x&gt; ", "<ul><li>", "</li></ul>", "<!-- a <b> c -->",
         "<!DOCTYPE html>", "<img src=a.png alt>", "<td colspan=2>", '<ac:structured-macro ac:name="code">', "</ac:structured-macro>", '<ri:user ri:account-id="1"/>', "\n", "<input disabled value='a>b'>", '<x y = "1" z>', "&nbsp;", "&#38;", "<h2>"]


class Log:
    def __init__(self):
        super().__init__()
        self.seen = []

    def handle_starttag(self, tag, attrs):
        self.seen.append((tag, *attrs))

    def handle_endtag(self, tag):
        self.seen.append(f"/{tag}")

    def handle_comment(self, data):
        self.seen.append(("comment", data))

    def handle_data(self, data):
        if self.seen and isinstance(self.seen[-1], list):
            self.seen[-1][0] += data
        else:
            self.seen.append([data])


class Ours(Log, Reader):
    pass


class Pythons(Log, HTMLParser):
    pass


def read(kind, text):
    p = kind()
    p.feed(text)
    if kind is Pythons:
        p.close()
    return p.seen


def test_both_programs_have_the_same_reader():
    if (ROOT / "standingrule_connect").is_dir():
        assert (ROOT / "standingrule_connect/markup.py").read_bytes() == (ROOT / "standingrule/markup.py").read_bytes()


def test_ordinary_pages_are_read_like_python_reads_them():
    r = random.Random(7)
    for _ in range(3000):
        page = "".join(r.choices(WHOLE, k=r.randint(1, 9)))
        assert read(Ours, page) == read(Pythons, page), page


@pytest.mark.parametrize("page, seen", [
    ("a <b c", [["a <b c"]]), ("a <!-- open", [["a <!-- open"]]), ("a <![CDATA[ open", [["a <![CDATA[ open"]]), ("3 < 5 > 4", [["3 < 5 > 4"]]), ("a</>b", [["ab"]]), ("<!-->x", [("comment", ""), ["x"]]), ("<!--->x", [("comment", ""), ["x"]]),
    ("<a b='x>y</a><p>z", [("a",), ["y"], "/a", ("p",), ["z"]]), ("<script>if (a < '</p>') </SCRIPT >x", [("script",), ["if (a < '</p>') "], "/script", ["x"]]), ("<script>never closed <p>", [("script",), ["never closed <p>"]]), ("<script/><p>", [("script",), "/script", ("p",)]),
])
def test_what_cannot_be_read_stays_as_text(page, seen):
    assert read(Ours, page) == seen


def test_code_from_a_wiki_is_no_markup():
    assert "if (a < b) <p>" in convert.html("<ac:plain-text-body><![CDATA[if (a < b) <p>]]></ac:plain-text-body>")[1]


@pytest.mark.parametrize("nasty", ["<", "<!--", "<!-- a -", "<![CDATA[", "<!", "<?", "</", "</a", "<a <a", "<a b='", '<a b="', "<a b='\"", "<a =", "<a/", "<a b", "<a\n", "<a b=c ", "<a b='>", "<script>", "<script></", "<ul><li>", "&", "&#"])
def test_a_hostile_page_does_not_stop_the_import(nasty):
    """Python's own reader needed more than 40 seconds for nine of these before the versions of mid-2025."""
    start = time.monotonic()
    convert.html(nasty * (200_000 // len(nasty)))
    assert time.monotonic() - start < 10
