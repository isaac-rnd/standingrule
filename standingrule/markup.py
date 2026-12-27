"""A small reader for HTML from wikis.

Python's own `html.parser` needs minutes for some broken pages of 200 KB before the versions of mid-2025, and what it makes of a broken page differs
from version to version. This one looks at every passage once. What it cannot read stays as text, so that nothing disappears in silence.

The same file stands in both programs, because neither needs the other; a test compares them.
"""
from __future__ import annotations

import html
import re

NAME = re.compile(r"[a-zA-Z][^ \t\n\r\f/>]*")
GAP = re.compile(r"[ \t\n\r\f/]*")
ATTRIBUTE = re.compile(r"=?[^ \t\n\r\f/>=]*")
EQUALS = re.compile(r"[ \t\n\r\f]*=[ \t\n\r\f]*")
BARE = re.compile(r"[^ \t\n\r\f>]*")
RAW = {x: re.compile(rf"</{x}(?=[ \t\n\r\f/>])", re.I) for x in ("script", "style")}           # nothing between these two tags is markup

Attributes = list[tuple[str, str | None]]


class Reader:
    """Calls the methods below for what it finds; their names are those of `html.parser`."""

    def handle_starttag(self, tag: str, attrs: Attributes) -> None: ...
    def handle_endtag(self, tag: str) -> None: ...
    def handle_data(self, data: str) -> None: ...
    def handle_comment(self, data: str) -> None: ...
    def handle_cdata(self, data: str) -> None: ...

    def handle_startendtag(self, tag: str, attrs: Attributes) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def feed(self, text: str) -> None:
        self._text, self._missing, self._loose = text, set(), False
        told = at = 0                                                                          # everything before `told` has been reported
        while (at := text.find("<", at)) >= 0:
            after, report = self._piece(at)
            if not after:                                                                      # a `<` that begins nothing is text
                at += 1
                continue
            if told < at:
                self.handle_data(html.unescape(text[told:at]))
            told = at = after
            if report:
                name, *values = report
                getattr(self, f"handle_{name}")(*values)
                if name == "starttag" and values[0] in RAW:
                    stop = RAW[values[0]].search(text, after)
                    at = stop.start() if stop else len(text)
        if told < len(text):
            self.handle_data(html.unescape(text[told:]))

    def _end(self, mark: str, start: int) -> int:
        """Where the next `mark` ends; 0 when there is none. What is missing once is not searched again: that is what takes minutes elsewhere."""
        found = -1 if mark in self._missing else self._text.find(mark, start)
        if found < 0:
            self._missing.add(mark)
            return 0
        return found + len(mark)

    def _piece(self, at: int) -> tuple[int, tuple]:
        """Where the piece of markup ends that begins at `at` (0: it is none), and what to report."""
        text = self._text
        if text.startswith("<!--", at):
            if text.startswith(("<!-->", "<!--->"), at):
                return text.index(">", at) + 1, ("comment", "")
            after = self._end("-->", at + 4)
            return after, ("comment", text[at + 4:after - 3])
        if text.startswith("<![CDATA[", at):
            after = self._end("]]>", at + 9)
            return after, ("cdata", text[at + 9:after - 3])
        if text.startswith(("<!", "<?"), at):
            return self._end(">", at + 2), ()
        if text.startswith("</", at):
            name = NAME.match(text, at + 2)
            return self._end(">", at + 2), ("endtag", name[0].lower()) if name else ()
        name = NAME.match(text, at + 1)
        if not name:
            return 0, ()
        after, attrs, single = self._tag(name.end())
        if not after and not self._loose:                                                      # a quote is open until the end of the page: from here on a tag ends at the next `>`
            self._loose = True
            after, attrs, single = self._tag(name.end())
        return after, ("startendtag" if single else "starttag", name[0].lower(), attrs)

    def _tag(self, at: int) -> tuple[int, Attributes, bool]:
        """Where the tag ends (0: nowhere), its attributes, and whether it ends with `/>`."""
        text, attrs = self._text, []
        if self._loose:
            return self._end(">", at), attrs, False
        while True:
            gap = GAP.match(text, at)
            at = gap.end()
            if at == len(text):
                return 0, attrs, False
            if text[at] == ">":
                return at + 1, attrs, gap[0].endswith("/")
            name = ATTRIBUTE.match(text, at)
            at, value = name.end(), None
            if equals := EQUALS.match(text, at):
                at = equals.end()
                if text.startswith(("'", '"'), at):
                    after = self._end(text[at], at + 1)
                    if not after:
                        return 0, attrs, False
                    value, at = text[at + 1:after - 1], after
                else:
                    bare = BARE.match(text, at)
                    value, at = bare[0], bare.end()
            attrs.append((name[0].lower(), None if value is None else html.unescape(value)))
