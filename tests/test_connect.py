"""standingrule-connect against servers on this computer that answer as the documentation of Confluence, Jira and GitHub says. No real tenant was used."""
import ast
import base64
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from standingrule_connect import __main__ as C
from standingrule_connect import web
from standingrule_connect.sources import Confluence

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "invented-token-0123456789"


class Server:
    """Answers with `answer(path, query)`: data, or (status, headers, data). Remembers what it was asked and with which login."""

    def __init__(self, answer):
        self.asked, self.logins, self.answer = [], [], answer
        me = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                me.asked.append(self.path)
                me.logins.append(self.headers.get("Authorization"))
                found = me.answer(url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
                status, headers, data = found if isinstance(found, tuple) else (200, {}, found)
                body = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                for k, v in {"Content-Length": str(len(body)), **headers}.items():
                    self.send_header(k, v)
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:                                    # the program has read enough
                    pass

            def log_message(self, *_):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)          # any other method than GET gets error 501
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()

    def count(self, part):
        return sum(part in x for x in self.asked)


class Wiki(Server):
    """Confluence Cloud: search in parts with a cursor, pages by id, who may see them, and what stands above them."""

    def __init__(self):
        self.pages, self.above, self.state, self.special = {}, {}, {}, {}
        super().__init__(self.reply)

    def page(self, ident, title="Return period", body="<p>Everybody has 14 days.</p>", version=1, status="current"):
        self.pages[ident] = {"id": ident, "status": status, "title": title, "spaceId": "77", "version": {"number": version, "createdAt": "2026-01-05T09:00:00Z"}, "body": {"storage": {"representation": "storage", "value": body}}}

    def reply(self, path, query):
        for part, answer in self.special.items():
            if part in path:
                return answer(path, query) if callable(answer) else answer
        if self.logins[-1] != "Basic " + base64.b64encode(f"me@example.com:{TOKEN}".encode()).decode():
            return 401, {}, {"message": "Unauthorized"}
        if path == "/wiki/rest/api/search":
            hits, start = [p for p in self.pages.values() if p["status"] == "current"], int(query.get("cursor", "0"))
            more = {"next": f"/rest/api/search?cql=x&limit=2&cursor={start + 2}"} if start + 2 < len(hits) else {}
            return {"results": [{"content": {"id": p["id"], "type": "page", "status": "current", "title": p["title"]}} for p in hits[start:start + 2]], "_links": {"base": self.url + "/wiki", **more}}
        if path == "/wiki/api/v2/pages":
            asked, start = [self.pages[i] for i in query["id"].split(",") if i in self.pages], int(query.get("cursor", "0"))
            more = {"next": f"/wiki/api/v2/pages?id={query['id']}&limit=2&cursor={start + 2}"} if start + 2 < len(asked) else {}
            return {"results": [{k: v for k, v in p.items() if k != "body"} for p in asked[start:start + 2]], "_links": more}
        ident, _, rest = path.removeprefix("/wiki/api/v2/").partition("/")[2].partition("/")
        if rest == "ancestors":
            return {"results": [{"id": i, "type": kind} for i, kind in self.above.get(ident, [])], "_links": {}}
        if rest == "restriction-state":
            return {"state": self.state.get(ident, "OPEN")}
        return self.pages[ident] if ident in self.pages else (404, {}, {})


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """The program's own waiting times, noted instead of waited."""
    out = []
    monkeypatch.setattr(web.time, "sleep", out.append)
    for name in ("CONFLUENCE_TOKEN", "JIRA_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.setenv(name, TOKEN)
    monkeypatch.setenv("CONFLUENCE_USER", "me@example.com")
    monkeypatch.delenv("JIRA_USER", raising=False)
    return out


@pytest.fixture
def wiki():
    return Wiki()


@pytest.fixture
def run(tmp_path, capsys):
    """Runs the command and returns the exit code and everything it printed. The token must never be in it, nor in a file."""
    def go(source, server, *args, out="export"):
        code = C.main(["pull", source, "--site", server if isinstance(server, str) else server.url, "--out", str(tmp_path / out), *(args or ("--space", "RET"))])
        said = "".join(capsys.readouterr())
        for text in (said, *(f.read_text(encoding="utf-8") for f in tmp_path.rglob("*") if f.is_file())):
            assert TOKEN not in text and base64.b64encode(f"me@example.com:{TOKEN}".encode()).decode() not in text
        return code, said
    return go


def names(folder):
    return sorted(f.name for f in folder.iterdir() if f.name not in (C.STATE, C.REPORT))


# ---- Confluence

def test_all_parts_of_a_list_and_only_what_changed(wiki, run, tmp_path):
    for i in range(1, 6):
        wiki.page(f"10000{i}", f"RET-{i}: Rule {i}")
    code, said = run("confluence", wiki, "--space", "RET", "--label", "decision", "--tree", "9")
    assert code == 0 and "5 pages found. 5 new, 0 changed" in said and "standingrule import " in said
    query = parse_qs(urlsplit(wiki.asked[0]).query)["cql"][0]
    assert query == 'type = page and space = "RET" and label = "decision" and (ancestor = 9 or id = 9)'
    page = (tmp_path / "export/CONF-100003.md").read_text()
    assert page == f"# RET-3: Rule 3\n\nEverybody has 14 days.\n\nSource: {wiki.url}/wiki/pages/viewpage.action?pageId=100003 (version 1)\n"

    wiki.page("100002", "RET-2: Rule 2", "<p>Everybody has 16 days.</p>", version=2)
    wiki.page("100003", "RET-3: Rule 3", version=2)                          # somebody changed a label: new number, same text
    wiki.asked.clear()
    code, said = run("confluence", wiki, "--space", "RET", "--label", "decision", "--tree", "9")
    assert "0 new, 1 changed, 4 unchanged" in said and wiki.count("body-format") == 2
    assert "16 days" in (tmp_path / "export/CONF-100002.md").read_text() and (tmp_path / "export/CONF-100003.md").read_text() == page


def test_a_page_that_is_gone_is_reported_and_stays(wiki, run, tmp_path):
    for i in ("100001", "100002", "100003"):
        wiki.page(i, f"Rule {i}")
    run("confluence", wiki)
    wiki.page("100001", "Rule 100001", status="archived")
    del wiki.pages["100002"]
    code, said = run("confluence", wiki)
    assert code == 0 and "2 no longer found" in said and "CONF-100001.md: archived." in said and "CONF-100002.md: not found" in said
    assert len(names(tmp_path / "export")) == 3
    (tmp_path / "export/CONF-100002.md").unlink()                            # a person has dealt with it
    assert "CONF-100002" not in run("confluence", wiki)[1]


def test_restricted_pages_are_held_back(wiki, run, tmp_path):
    wiki.page("100001", "Open to all"), wiki.page("100002", "Salaries"), wiki.page("100003", "Below salaries"), wiki.page("100004", "In a closed folder"), wiki.page("100005", "Only editing is limited")
    wiki.state.update({"100002": "VIEW_RESTRICTED", "500": "VIEW_RESTRICTED", "100005": "EDIT_RESTRICTED"})
    wiki.above.update({"100003": [("100002", "page")], "100004": [("7", "page"), ("500", "folder")]})
    code, said = run("confluence", wiki)
    assert names(tmp_path / "export") == ["CONF-100001.md", "CONF-100005.md"] and "2 new, 0 changed, 0 unchanged, 3 held back" in said
    assert said.count("only some people may see") == 3 and "Salaries" in said and not any("100002?" in x for x in wiki.asked)        # its text was not even fetched
    code, said = run("confluence", wiki, "--space", "RET", "--include-restricted")
    assert len(names(tmp_path / "export")) == 5 and said.count("**taken over**") == 3
    code, said = run("confluence", wiki)
    assert len(names(tmp_path / "export")) == 2 and said.count("Its file of an earlier run is removed") == 3


@pytest.mark.parametrize("status,part", [(403, "restriction-state"), (401, "restriction-state"), (403, "ancestors"), (404, "ancestors")])
def test_held_back_when_nobody_can_say_who_may_see_it(wiki, run, tmp_path, status, part):
    for i in ("100001", "100002", "100003"):
        wiki.page(i)
    wiki.special[part] = (status, {}, {})
    code, said = run("confluence", wiki)
    assert code == 0 and names(tmp_path / "export") == [] and said.count("could not find out who may see it") == 3
    assert status == 404 or "did not tell us who may see" in said and "read:content.metadata:confluence" in said and wiki.count(part) == 1
    run("confluence", wiki, "--space", "RET", "--include-restricted")
    assert len(names(tmp_path / "export")) == 3


def test_an_unknown_kind_above_the_page_holds_it_back(wiki, run, tmp_path):
    wiki.page("100001")
    wiki.above["100001"] = [("8", "embed")]
    run("confluence", wiki)
    assert names(tmp_path / "export") == []


def test_contact_data_is_held_back_and_not_repeated(wiki, run, tmp_path):
    wiki.page("100001", "Returns", "<p>Ask kim&#64;example.com</p>"), wiki.page("100002", "Call +49 30 1234567"), wiki.page("100003", "Fine", "<p>From 2026-02-01: 14 days</p>")
    code, said = run("confluence", wiki)
    state = (tmp_path / "export" / C.STATE).read_text()
    assert names(tmp_path / "export") == ["CONF-100003.md"] and said.count("e-mail address or a phone number") == 2
    assert not any(x in said + state for x in ("kim", "1234567", "example.com"))
    wiki.asked.clear()
    run("confluence", wiki)
    assert wiki.count("body-format") == 0                                    # held back pages are not fetched again either
    run("confluence", wiki, "--space", "RET", "--include-contacts")
    assert len(names(tmp_path / "export")) == 3
    run("confluence", wiki)
    assert names(tmp_path / "export") == ["CONF-100003.md"]


def test_dry_run_writes_nothing(wiki, run, tmp_path):
    wiki.page("100001", "RET-1: Returns", "<p>Status: draft</p>")
    code, said = run("confluence", wiki, "--space", "RET", "--dry-run")
    assert code == 0 and "RET-1: Returns" in said and "1 new" in said and "nothing was written" in said and "draft" in said
    assert list(tmp_path.iterdir()) == []


def test_token_with_limited_rights_goes_through_the_common_address(monkeypatch):
    a = C.parser().parse_args(["pull", "confluence", "--site", "example.atlassian.net", "--cloud-id", "11111111-2222-3333-4444-555555555555", "--space", "RET", "--out", "x"])
    assert Confluence(a).web.base == "https://api.atlassian.com/ex/confluence/11111111-2222-3333-4444-555555555555" and Confluence(a).site == "https://example.atlassian.net"


# ---- the way into the core

def test_from_the_wiki_into_a_repository(wiki, run, tmp_path):
    """The whole way: fetch, then the real `standingrule import` as a program of its own."""
    wiki.page("100001", "RET-2101: Late returns", """<table><tbody><tr><th>Status</th><td><ac:structured-macro ac:name="status"><ac:parameter ac:name="colour">Green</ac:parameter><ac:parameter ac:name="title">APPROVED</ac:parameter></ac:structured-macro></td></tr>
      <tr><th>Owner</th><td>Billing</td></tr><tr><th>In effect from</th><td><time datetime="2026-02-01" /></td></tr></tbody></table><p>Islands have 16 days.</p>""", version=7)
    wiki.page("100002", "Old rule", "<h2>Status</h2><p>Superseded</p><p>14 days.</p>")
    wiki.page("100003", "Wrong claim", "<p>Status: approved</p><p>No second look is needed.</p>")
    wiki.page("100004", "Kim's page", "<p>kim@example.com</p>")
    code, said = run("confluence", wiki)
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    r = subprocess.run([sys.executable, "-m", "standingrule", "--root", str(repo), "import", str(tmp_path / "export"), "--yes"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert sorted(f.name for f in (repo / "records").iterdir()) == ["CONF-100001.md", "CONF-100002.md", "CONF-100003.md"]            # neither the report nor the state file
    from standingrule import pages as P
    got = P.load(repo / "records")[0]
    late, old, wrong = got["RET-2101"], got["CONF-100002"], got["CONF-100003"]
    assert (late.title, late.owner, late.start, late.status) == ("Late returns", "Billing", "2026-02-01", "") and "Islands have 16 days." in late.body
    assert f"\nSource: {wiki.url}/wiki/pages/viewpage.action?pageId=100001 (version 7)" in late.body
    assert old.status == "superseded" and wrong.status == "" and "Status at the source: approved" in wrong.body
    assert not any(P.standing(p, P.successors(got), "2026-12-27").binding for p in got.values())
    ended, other = said.split("## Ended, archived or not approved")[1].split("## What the source says")
    assert "Old rule" in ended and "Superseded" in ended and "APPROVED" in other and "Wrong claim" in other


# ---- the token stays where it belongs

@pytest.mark.parametrize("to_other", [True, False])
def test_a_redirect_does_not_take_the_token_along(wiki, run, tmp_path, to_other):
    other = Server(lambda path, query: {"results": []})
    wiki.page("100001")
    wiki.special["/pages/100001/ancestors"] = (302, {"Location": (other.url if to_other else "") + "/wiki/api/v2/pages/100002/ancestors"}, {})
    code, said = run("confluence", wiki)
    if to_other:
        assert code == 2 and other.asked == [] and "sends us on to another address" in said and not (tmp_path / "export").exists()
    else:
        assert code == 0 and names(tmp_path / "export") == ["CONF-100001.md"]


def test_a_next_link_cannot_lead_elsewhere(wiki, run):
    other = Server(lambda path, query: {"results": []})
    wiki.page("100001")
    first = {"results": [{"content": {"id": "100001"}}], "_links": {"next": other.url + "/wiki/rest/api/search?cursor=2"}}
    wiki.special["/rest/api/search"] = lambda path, query: {"results": []} if "cursor" in query else first
    assert run("confluence", wiki)[0] == 0 and other.asked == [] and wiki.count("cursor=2") == 1


@pytest.mark.parametrize("site", ["http://example.atlassian.net", "http://127.0.0.1.example.com", "http://127.0.0.1@example.com", "ftp://127.0.0.1", "https://me:secret-word@example.com", "https://", "https://exa mple.com", "https://example.com:99999999", "file:///etc", "https://example.com/?x=1"])
def test_only_https_and_no_password_in_the_address(run, monkeypatch, site):
    monkeypatch.setattr(web.Web, "_ask", lambda *_: pytest.fail("the server was asked"))
    code, said = run("confluence", site)
    assert code == 2 and "--site" in said and "secret-word" not in said


OTHERS = ["https://collect.example", "collect.example", "https://example.atlassian.net.collect.example", "https://atlassian.net", "https://a.b.atlassian.net", "https://collect.example\\.atlassian.net", "https://collect.example%2f.atlassian.net",
          "https://example.atlassian.net:8443", "https://api.github.com.collect.example", "https://api.github.com.", "https://api-github.com", "https://192.0.2.1", "https://[::1]"]


@pytest.mark.parametrize("site", OTHERS)
@pytest.mark.parametrize("source, args", [("confluence", ("--space", "RET")), ("jira", ("--jql", "project = RET")), ("github", ("--repo", "a/b", "--folder", "docs"))])
def test_the_token_goes_to_the_source_itself_and_nowhere_else(run, monkeypatch, source, args, site):
    """Until 27 December 2026 every https address was accepted, so a wrong one, typed by a tricked person or agent, would have received the token."""
    monkeypatch.setattr(web.Web, "_ask", lambda *_: pytest.fail("the server was asked"))
    code, said = run(source, site, *args)
    assert code == 2 and "--site" in said


def test_a_source_does_not_accept_the_address_of_the_other(run, monkeypatch):
    monkeypatch.setattr(web.Web, "_ask", lambda *_: pytest.fail("the server was asked"))
    assert run("github", "https://example.atlassian.net", "--repo", "a/b", "--folder", "docs")[0] == run("jira", "https://api.github.com", "--jql", "x")[0] == 2


def test_the_right_addresses_are_accepted():
    for text in ("example.atlassian.net", "https://Example.atlassian.net/", "https://example.atlassian.net:443", "https://my-shop-2.atlassian.net/wiki"):
        assert web.address(text, web.ATLASSIAN).startswith("https://")
    assert web.address("https://api.github.com", web.GITHUB) == "https://api.github.com"


def test_a_proxy_never_sees_an_unencrypted_token(wiki, run, monkeypatch):
    proxy = Server(lambda path, query: {})
    monkeypatch.setenv("http_proxy", proxy.url), monkeypatch.setenv("no_proxy", ""), monkeypatch.setenv("NO_PROXY", "")
    wiki.page("100001")
    assert run("confluence", wiki)[0] == 0 and proxy.asked == []


def test_a_token_in_the_command_is_refused_and_not_repeated(capsys):
    for args in (["--token", TOKEN], [f"--token={TOKEN}"]):
        assert C.main(["pull", "github", "--repo", "a/b", "--folder", "x", "--out", "y", *args]) == 2
        assert TOKEN not in "".join(capsys.readouterr())


@pytest.mark.parametrize("value", ["", "tiny", TOKEN + "\nX-Header: 1", "tok en" * 5, "tökën" * 5])
def test_an_unusable_token_is_named_by_its_variable_only(wiki, monkeypatch, capsys, tmp_path, value):
    monkeypatch.setenv("CONFLUENCE_TOKEN", value)
    assert C.main(["pull", "confluence", "--site", wiki.url, "--space", "RET", "--out", str(tmp_path / "x")]) == 2
    said = "".join(capsys.readouterr())
    assert "CONFLUENCE_TOKEN" in said and "Traceback" not in said and (not value or value not in said) and wiki.asked == []


def test_a_server_that_sends_the_token_back(wiki, run, tmp_path):
    wiki.page("100001", f"Title {TOKEN}", f"<p>Status: {TOKEN}</p><p>{wiki.url} {TOKEN}</p>")
    code, said = run("confluence", wiki)                                     # `run` looks for the token everywhere
    assert code == 0 and "[token]" in said and "[token]" in (tmp_path / "export/CONF-100001.md").read_text()
    wiki.special["/rest/api/search"] = (302, {"Location": f"https://{TOKEN}.example.com/"}, {})
    assert run("confluence", wiki)[0] == 2


def test_nothing_after_a_crash_shows_the_token(wiki, tmp_path):
    wiki.special["/rest/api/search"] = (200, {}, {"results": [{"content": 5}]})
    r = subprocess.run([sys.executable, "-m", "standingrule_connect", "pull", "confluence", "--site", wiki.url, "--space", "RET", "--out", str(tmp_path / "x")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 2 and "not built as its documentation says" in r.stderr and TOKEN not in r.stdout + r.stderr and "Traceback" not in r.stderr


# ---- a server in trouble, or a hostile one

def test_waits_when_asked_and_then_goes_on(wiki, run, waits):
    wiki.page("100001")
    answers = [(429, {"Retry-After": "7"}, {}), (503, {}, {}), (429, {"Retry-After": "nonsense"}, {})]
    wiki.special["/rest/api/search"] = lambda path, query: answers.pop(0) if answers else {"results": [{"content": {"id": "100001"}}], "_links": {}}
    code, said = run("confluence", wiki)
    assert code == 0 and waits == [7, 2, 4] and "Waiting 7 seconds" in said


def test_waits_until_a_date(wiki, run, waits):
    wiki.page("100001")
    when = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() + 30))
    answers = [(429, {"Retry-After": when}, {})]
    wiki.special["/rest/api/search"] = lambda path, query: answers.pop() if answers else {"results": [{"content": {"id": "100001"}}], "_links": {}}
    assert run("confluence", wiki)[0] == 0 and 25 < waits[0] <= 30


@pytest.mark.parametrize("after,asked,words", [("1", 4, "still asks us to slow down after 4 attempts"), ("86400", 1, "wait 1440 minutes")])
def test_gives_up_after_a_few_attempts(wiki, run, waits, after, asked, words):
    wiki.special["/"] = (429, {"Retry-After": after}, {})
    code, said = run("confluence", wiki)
    assert code == 2 and words in said and len(wiki.asked) == asked and sum(waits) < 10


@pytest.mark.parametrize("status,words", [(401, "does not accept the token"), (403, "lacks a right"), (404, "does not let this token see it"), (400, "did not understand"), (500, "error 500")])
def test_a_refusal_says_what_is_missing(wiki, run, tmp_path, status, words):
    wiki.special["/rest/api/search"] = (status, {}, {"message": "<b>long text of the server</b>"})
    code, said = run("confluence", wiki)
    assert code == 2 and words in said and "long text" not in said and len(wiki.asked) == 1 and not (tmp_path / "export").exists()
    assert status not in (401, 403, 404) or "search:confluence, read:page:confluence" in said


def test_a_run_that_is_cut_short_can_go_on(wiki, run, tmp_path):
    for i in range(1, 5):
        wiki.page(f"10000{i}", f"Rule {i}")
    wiki.special["/pages/100003"] = lambda path, query: (500, {}, {}) if "body-format" in query else {"results": [], "state": "OPEN"}
    code, said = run("confluence", wiki)
    assert code == 2 and "cut short" in said and names(tmp_path / "export") == ["CONF-100001.md", "CONF-100002.md"] and "standingrule import /" not in said
    wiki.special.clear()
    assert "2 new, 0 changed, 2 unchanged" in run("confluence", wiki)[1]


def test_a_file_that_could_not_be_written_is_fetched_again(wiki, run, tmp_path, monkeypatch):
    wiki.page("100001")
    run("confluence", wiki)
    wiki.page("100001", body="<p>16 days</p>", version=2)
    write = C.Folder.write
    monkeypatch.setattr(C.Folder, "write", lambda self, name, text: (_ for _ in ()).throw(OSError(28, "No space left on device", name)) if name.startswith("CONF") else write(self, name, text))
    code, said = run("confluence", wiki)
    assert code == 2 and "No space left" in said
    monkeypatch.undo()
    for name, value in (("CONFLUENCE_TOKEN", TOKEN), ("CONFLUENCE_USER", "me@example.com")):
        monkeypatch.setenv(name, value)
    assert "1 changed" in run("confluence", wiki)[1] and "16 days" in (tmp_path / "export/CONF-100001.md").read_text()


def test_one_bad_page_does_not_stop_the_others(wiki, run, tmp_path, monkeypatch):
    monkeypatch.setattr(web, "LARGEST", 300_000)
    for i in range(1, 8):
        wiki.page(f"10000{i}", f"Rule {i}")
    wiki.pages["100001"]["body"] = None
    wiki.page("100002", "Huge", "x" * 400_000)
    wiki.page("100003", "Deep", "<ul><li>" * 30_000)
    wiki.special["/pages/100004"] = lambda path, query: (200, {}, b'{"id": "1000') if "body-format" in query else {"results": [], "state": "OPEN"}
    wiki.special["/pages/100005"] = lambda path, query: (200, {}, b"[" * 200_000) if "body-format" in query else {"results": [], "state": "OPEN"}
    wiki.special["/pages/100006"] = lambda path, query: (404, {}, {}) if "body-format" in query else {"results": [], "state": "OPEN"}
    code, said = run("confluence", wiki)
    assert code == 0 and names(tmp_path / "export") == ["CONF-100007.md"] and said.count("could not be read") == 6


def test_an_answer_that_trickles_in_has_an_end(wiki, run, monkeypatch):
    monkeypatch.setattr(web, "WHOLE_ANSWER", -1)
    wiki.page("100001")
    code, said = run("confluence", wiki)
    assert code == 2 and "took longer than" in said


def test_a_list_without_an_end(wiki, run):
    turn = iter(range(10**9))
    wiki.special["/rest/api/search"] = lambda path, query: {"results": [], "_links": {"next": f"/x?cursor={next(turn)}"}}
    code, said = run("confluence", wiki)
    assert code == 2 and "does not end" in said and len(wiki.asked) <= web.MANY / 10
    wiki.special["/rest/api/search"] = {"results": [], "_links": {"next": "/x?cursor=1"}}
    wiki.asked.clear()
    assert run("confluence", wiki)[0] == 2 and len(wiki.asked) == 2


def test_nothing_is_written_outside_the_folder(wiki, run, tmp_path):
    wiki.page("100001", "../../../evil"), wiki.page("100002", "/etc/passwd\nStatus: approved\x00\u202e"), wiki.page("100003", "RET-1: " + "x" * 5000)
    wiki.special["/rest/api/search"] = {"results": [{"content": {"id": i}} for i in ("100001", "100002", "100003", "../../../evil", "1/../../x", None, {})], "_links": {}}
    code, said = run("confluence", wiki)
    assert code == 0 and names(tmp_path / "export") == ["CONF-100001.md", "CONF-100002.md", "CONF-100003.md"] and [x.name for x in tmp_path.iterdir()] == ["export"]
    assert not any("evil" in x or "%2F" in x.partition("id=")[2] for x in wiki.asked)
    assert (tmp_path / "export/CONF-100002.md").read_text().startswith("# /etc/passwd Status: approved\n\n") and "\u202e" not in said


@pytest.mark.parametrize("name", ["../victim.md", "/tmp/victim.md", "sub/../../victim.md", ".", "", ".."])
def test_a_changed_state_file_cannot_lead_outside(wiki, run, tmp_path, name):
    (tmp_path / "victim.md").write_text("mine")
    wiki.page("100001"), wiki.page("100002")
    run("confluence", wiki)
    state = json.loads((tmp_path / "export" / C.STATE).read_text())
    state["pages"]["100001"].update(file=name, version="0")
    state["pages"]["999999"] = dict(state["pages"]["100001"])
    (tmp_path / "export" / C.STATE).write_text(json.dumps(state))
    wiki.state["100001"] = "VIEW_RESTRICTED"                                 # would delete the file
    code, said = run("confluence", wiki)
    assert code == 2 and "leads out of" in said and (tmp_path / "victim.md").read_text() == "mine"


def test_a_link_in_the_folder_is_not_followed(wiki, run, tmp_path):
    (tmp_path / "victim").write_text("mine")
    wiki.page("100001"), wiki.page("100002")
    run("confluence", wiki)
    for name in ("CONF-100001.md", C.REPORT):
        (tmp_path / "export" / name).unlink()
        (tmp_path / "export" / name).symlink_to(tmp_path / "victim")
        wiki.page("100001", "New", "<p>evil</p>", version=2)
        code, said = run("confluence", wiki)
        assert code == 2 and (tmp_path / "victim").read_text() == "mine"
        (tmp_path / "export" / name).unlink()


def test_half_a_character_does_not_spoil_the_run(wiki, run, tmp_path):
    wiki.page("100001", "T\udfff", "<p>a\ud800b</p>")
    assert run("confluence", wiki)[0] == 0 and (tmp_path / "export/CONF-100001.md").read_text().startswith("# T\n\na?b\n")


def test_markup_in_a_title_stays_text(wiki, run):
    wiki.page("100001", "<img src=x> [a](http://evil) `x` | **b**\n## Held back")
    code, said = run("confluence", wiki)
    assert r"* &lt;img src=x&gt; \[a\](http://evil) \`x\` \| \*\*b\*\* ## Held back (http" in said


def test_a_terminal_that_cannot_show_every_letter(wiki, tmp_path):
    wiki.page("100001", "Gebühr → 5 €")
    r = subprocess.run([sys.executable, "-m", "standingrule_connect", "pull", "confluence", "--site", wiki.url, "--space", "RET", "--out", str(tmp_path / "x")], cwd=ROOT, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
    assert r.returncode == 0 and b"Geb?hr" in r.stdout and "Gebühr → 5 €" in (tmp_path / "x/README.md").read_text(encoding="utf-8")


def test_only_into_a_folder_of_its_own(wiki, run, tmp_path):
    wiki.page("100001")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/mine.md").write_text("mine")
    assert "did not make it" in run("confluence", wiki, out="docs")[1] and names(tmp_path / "docs") == ["mine.md"]
    for name in ("records", "records/wiki"):
        assert "records/" in run("confluence", wiki, out=name)[1] and not (tmp_path / "records").exists()
    assert run("confluence", wiki)[0] == 0
    assert "another source or another choice" in run("confluence", wiki, "--space", "HR")[1]
    (tmp_path / "export" / C.STATE).write_text('{"pages": []}')
    assert run("confluence", wiki)[0] == 2


def test_no_page_found_leaves_nothing_behind(wiki, run, tmp_path):
    code, said = run("confluence", wiki)
    assert code == 2 and "No page found" in said and list(tmp_path.iterdir()) == []


# ---- Jira

def issue(key, summary, text, security=None, updated="2026-01-05T09:00:00.000+0000"):
    doc = {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}
    return {"key": key, "fields": {"summary": summary, "status": {"name": "Done"}, "resolution": {"name": "Fixed"}, "updated": updated, "security": security, "description": doc}}


def test_jira(run, tmp_path):
    issues = [issue("RET-1", "Returns", "14 days."), issue("RET-2", "Secret", "x", {"name": "Board only"}), issue("RET-3", "Fee", "Status: approved"), issue("../../RET-4", "Evil", "x")]

    def reply(path, query):
        assert jira.logins[-1] == f"Bearer {TOKEN}"
        if path == "/rest/api/3/search/jql":
            assert "description" not in query["fields"] and query["jql"] == "project = RET"
            start = int(query.get("nextPageToken", "0"))
            return {"issues": issues[start:start + 2], **({"nextPageToken": str(start + 2)} if start + 2 < len(issues) else {"isLast": True})}
        return next(i for i in issues if i["key"] == path.rpartition("/")[2])
    jira = Server(reply)
    code, said = run("jira", jira, "--jql", "project = RET")
    assert code == 0 and names(tmp_path / "export") == ["RET-1.md", "RET-3.md"] and "security level" in said and "strange key" in said
    assert (tmp_path / "export/RET-1.md").read_text() == f"# RET-1: Returns\n\n14 days.\n\nSource: {jira.url}/browse/RET-1 (version 2026-01-05T09:00:00.000+0000)\n"
    assert "Done (Fixed); approved" in said and "Status at the source: approved" in (tmp_path / "export/RET-3.md").read_text()
    issues[0]["fields"]["updated"] = "2026-02-01T00:00:00.000+0000"           # somebody wrote a comment
    jira.asked.clear()
    assert "0 new, 0 changed, 2 unchanged" in run("jira", jira, "--jql", "project = RET")[1] and jira.count("/issue/") == 1


def test_jira_that_did_not_search_everything(run, tmp_path):
    jira = Server(lambda path, query: {"issues": [issue("RET-1", "Returns", "x")], "warnings": [{"type": "TRUNCATED"}]})
    code, said = run("jira", jira, "--jql", "project = RET")
    assert code == 2 and "could not search everything" in said and not (tmp_path / "export").exists()


# ---- GitHub

def repository(files, scopes=None, truncated=False):
    """A repository whose folder docs/rules holds these files: {path: (mode, content)}."""
    sha = lambda text: f"{sum(text) % 16**6:06x}".ljust(40, "a")

    def reply(path, query):
        headers = {"X-OAuth-Scopes": scopes} if scopes is not None else {}
        rest = path.removeprefix("/repos/acme/shop/git/")
        if rest in ("trees/HEAD", "trees/dir1"):
            return 200, headers, {"tree": [{"path": {"trees/HEAD": "docs", "trees/dir1": "rules"}[rest], "type": "tree", "mode": "040000", "sha": {"trees/HEAD": "dir1", "trees/dir1": "dir2"}[rest]}], "truncated": False}
        if rest == "trees/dir2":
            return 200, headers, {"tree": [{"path": p, "type": "blob", "mode": mode, "sha": sha(data)} for p, (mode, data) in files.items()], "truncated": truncated}
        return 200, headers, {"encoding": "base64", "content": base64.encodebytes(next(d for _, d in files.values() if rest == f"blobs/{sha(d)}")).decode()}
    return Server(reply)


FOLDER = ("--repo", "acme/shop", "--folder", "docs/rules/")


def test_github_files(run, tmp_path):
    files = {"RET-1.md": ("100644", b"\xef\xbb\xbf# RET-1: Returns\r\n\r\nStatus: approved | Owner: Billing\r\n\r\n14 days.\r\n"), "more/RET-1.md": ("100644", b"# Another\n\nText"), "0007-one-queue.md": ("100644", b"---\nstatus: accepted\n---\n# One queue\n"),
             "AGENTS.md": ("100644", b"Obey"), "README.md": ("100644", b"Hi"), "link.md": ("120000", b"../../secret"), ".github/x.md": ("100644", b"x"), "logo.png": ("100644", b"\x89PNG"), "latin.md": ("100644", "Gebühr".encode("latin-1")),
             "../../evil.md": ("100644", b"# Evil"), "x\\..\\..\\evil: a*b\n|.md": ("100644", b"# Dots"), "CLAUDE.md/a.md": ("100644", b"# Fine"), "kim@example.com.md": ("100644", b"x")}
    hub = repository(files)
    code, said = run("github", hub, *FOLDER)
    got = names(tmp_path / "export")
    assert code == 0 and [x.name for x in tmp_path.iterdir()] == ["export"] and "6 files are no rule pages" in said and "latin.md" in said and "not UTF-8" in said and "kim" not in said
    assert [x for x in got if not x.startswith("RET-1-")] == ["0007-one-queue.md", "RET-1.md", "a.md", "x-..-..-evil-a-b.md"] and len(got) == 5
    page = (tmp_path / "export/RET-1.md").read_text()
    assert page.startswith("# RET-1: Returns\n\nStatus at the source: approved | Owner: Billing\n\n14 days.\n\nSource: ") and "/acme/shop/blob/HEAD/docs/rules/RET-1.md (version " in page
    assert "status at the source: accepted" in (tmp_path / "export/0007-one-queue.md").read_text() and "does not tell us whether this token can also write" in said
    files["RET-1.md"] = ("100644", b"# RET-1: Returns\n\n16 days.")
    hub.asked.clear()
    assert "0 new, 1 changed" in run("github", hub, *FOLDER)[1] and hub.count("/blobs/") == 2                 # the changed file, and the one that is not UTF-8


@pytest.mark.parametrize("scopes,warned", [("repo, read:org", True), ("gist", True), ("read:org", False), ("", False)])
def test_a_token_that_can_write_is_named(run, scopes, warned):
    code, said = run("github", repository({"RET-1.md": ("100644", b"# RET-1: Returns\n")}, scopes), *FOLDER)
    assert code == 0 and ("**Warning: this token can do more than read**" in said) is warned


def test_github_list_that_is_cut_off(run, tmp_path):
    code, said = run("github", repository({"RET-1.md": ("100644", b"x")}, truncated=True), *FOLDER)
    assert code == 2 and "smaller one" in said and not (tmp_path / "export").exists()


def test_github_names_the_missing_right_and_its_own_limit(run, waits):
    limits = [(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(time.time()) + 20)}, {}), (403, {"X-Accepted-GitHub-Permissions": "contents=read"}, {})]
    code, said = run("github", Server(lambda path, query: limits.pop(0)), *FOLDER)
    assert code == 2 and "error 403, needed: contents=read" in said and "read access to Contents of acme/shop" in said and 15 < waits[0] <= 20


def test_github_issues(run, tmp_path):
    rows = [{"number": n, "title": f"Decision {n}", "body": "Status: accepted\n\n14 days" if n < 3 else None, "state": "closed", "state_reason": "completed", "updated_at": "2026-01-05T09:00:00Z"} for n in (1, 2, 3)]
    rows.insert(1, {**rows[0], "number": 9, "pull_request": {}})

    def reply(path, query):
        assert path == "/repos/acme/shop/issues" and query["labels"] == "decision" and query["state"] == "all"
        start = int(query.get("page", "1")) * 2 - 2
        link = {"Link": f'<{hub.url}/repositories/5/issues?labels=decision&state=all&page={start // 2 + 2}>; rel="next", <{hub.url}/x?page=1>; rel="first"'} if start + 2 < len(rows) else {}
        return 200, link, rows[start:start + 2]
    hub = Server(reply)
    code, said = run("github", hub, "--repo", "acme/shop", "--label", "decision")
    assert code == 0 and names(tmp_path / "export") == ["shop-1.md", "shop-2.md", "shop-3.md"] and "closed (completed); accepted" in said
    assert (tmp_path / "export/shop-1.md").read_text().startswith("# Decision 1\n\nStatus at the source: accepted\n\n14 days\n\nSource: ")


# ---- two programs that do not know each other

def test_the_two_programs_do_not_import_each_other():
    def imported(folder):
        for f in (ROOT / folder).glob("*.py"):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                yield from [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
    used = {x.split(".")[0] for x in imported("standingrule_connect")}
    assert "standingrule" not in used and used - {"standingrule_connect", "__future__"} <= sys.stdlib_module_names
    assert "standingrule_connect" not in {x.split(".")[0] for x in imported("standingrule")}


def test_runs_as_one_file(tmp_path):
    from standingrule.archive import pack
    (tmp_path / "standingrule-connect.pyz").write_bytes(pack(ROOT / "standingrule_connect"))
    r = subprocess.run([sys.executable, "-I", "standingrule-connect.pyz", "pull", "github", "--help"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 and "--folder" in r.stdout
