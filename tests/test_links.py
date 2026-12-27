import pytest

from standingrule import links as L


def names(repo, *known):
    s = L.scan(repo.root, "records", frozenset(known))
    return {(x.rule, x.path, x.name) for x in s.links}, s.map_problems


@pytest.mark.parametrize("file,text,name", [
    ("a.py", "# rule: RET-1\n@cache\ndef f():\n    pass\n", "f"), ("a.py", "class A:\n    def g(self):\n        # rule: RET-1\n        return 1\n", "A.g"),
    ("a.py", "# rule: RET-1\nLIMIT = 4\n", "LIMIT"), ("a.ts", "// rule: RET-1\nexport async function f() {\n}\n", "f"),
    ("a.ts", "// rule: RET-1\nexport const f = (x) => x\n", "f"), ("A.java", "class A {\n  // rule: RET-1\n  public static int f(int x) {\n", "f"),
    ("a.go", "// rule: RET-1\nfunc (s *S) F(x int) int {\n", "F"), ("a.sql", "-- rule: RET-1\nCREATE OR REPLACE VIEW v AS\n", "v"),
    ("a.yaml", "# rule: RET-1\nmax_days: 14\n", "max_days"), ("a.rs", "/* rule: RET-1 */\npub fn f() {\n", None),
    ("a.js", "function a() {\n  // rule: RET-1\n  return 1;\n}\n\nfunction b() {}\n", "a"), ("a.py", "# rule: RET-1\nFEE = 4\n\ndef other():\n    pass\n", "FEE"),
    ("a.py", "class C:\n    # Rule: RET-1\n    def m(self):\n        pass\n", "C.m"), ("a.py", "rule_x = 3  # rule: RET-1\n\ndef other():\n    pass\n", "rule_x"),
    ("A.java", "class A {\n  // rule: RET-1\n  @Override\n  public int f(int x) {\n", "f"), ("a.js", "function a(x) {\n  // rule: RET-1\n  return g(x,\n    2)\n}\n", "a"),
])
def test_place_is_named(repo, file, text, name):
    repo.write(file, text)
    found, _ = names(repo)
    assert len(found) == 1
    if name:
        assert found == {("RET-1", file, name)}


def test_several_ids_and_what_is_not_a_link(repo):
    repo.write("a.py", '# rule: RET-1, PRI-22\nx = 1\nrule = "RET-3"\n# the rule: always ask\n# rule: no-number\n')
    assert {r for r, _, _ in names(repo)[0]} == {"RET-1", "PRI-22"}


def test_pages_and_generated_files_are_not_searched(repo):
    for f in ("records/a.md", ".claude/rules/business-rules/a.md", "docs.md"):
        repo.write(f, "# rule: RET-1\n")
    assert names(repo)[0] == set()


def test_ignored_files_are_not_searched(repo):
    repo.write(".gitignore", "build/\n")
    repo.write("build/a.py", "# rule: RET-1\n")
    assert names(repo)[0] == set()


def test_map(repo):
    repo.write("c.json", '{"fee": {"small": 4}}')
    repo.write("rules.map", "# comment\nc.json#fee.small  RET-1\nc.json#fee.big  RET-1\ngone.json  RET-1\nc.json\n")
    found, problems = names(repo)
    assert found == {("RET-1", "c.json", "fee.small")}
    assert [p.split(":")[1] for p in problems] == ["3", "4", "5"]


def test_a_comment_above_a_method_names_the_method(repo):
    repo.write("a.py", "class Fee:\n    x = 1\n\n    # rule: RET-1\n    @property\n    def amount(self):\n        return 1\n\n    y = 2  # rule: RET-2\n")
    assert names(repo)[0] == {("RET-1", "a.py", "Fee.amount"), ("RET-2", "a.py", "Fee")}


def test_names_without_a_digit_are_links_if_there_is_such_a_page(repo):
    repo.write("a.py", "# rule: refund-policy\nx = 1\n# rule: always ask first\n# rule: gone-policy\n")
    s = L.scan(repo.root, "records", frozenset({"refund-policy"}))
    assert [x.rule for x in s.links] == ["refund-policy"] and s.unread == [("a.py", 4, "gone-policy", "")]


def test_a_link_with_a_small_mistake_is_noticed(repo):
    """Without a word about it, somebody believes that the code is linked."""
    repo.page("PRK-105", "Three days.")
    repo.write("a.py", "# rule PRK-105\nx = 1\n# rule: PRK105\ny = 1\n# the rule PRK-105 says why\n# rule 5 of the style guide\nz = 1  /* rule PRK-105 */\n")
    out = [x for x in repo.sr("lint")[1].split("\n") if "[unread-link]" in x]
    assert len(out) == 3 and "a.py:1 " in out[0] and "Write `rule: PRK-105`" in out[0] and "a.py:3 " in out[1] and "Is it PRK-105?" in out[1] and "a.py:7 " in out[2], out


def test_html_comment_without_a_space(repo):
    repo.write("a.html", "<!-- rule: RET-2101-->\n<p>x</p>\n")
    assert {r for r, _, _ in names(repo)[0]} == {"RET-2101"}


def test_other_encodings_and_windows_line_ends(repo):
    (repo.root / "a.java").write_bytes("// geprüft\r\n// rule: RET-1\r\nint f(int x) {\r\n".encode("latin-1"))
    (repo.root / "u.sql").write_bytes("-- rule: RET-2\r\nCREATE VIEW v AS\r\n".encode("utf-16"))
    (repo.root / "b.bin").write_bytes(b"\0\1// rule: RET-9\n")
    assert names(repo)[0] == {("RET-1", "a.java", "f"), ("RET-2", "u.sql", "v")}


def test_large_files_are_counted_as_not_searched(repo):
    repo.write("big.sql", "-- rule: RET-1\n" + "x" * L.LARGEST)
    assert L.scan(repo.root, "records").skipped == ["big.sql"]


@pytest.mark.parametrize("key,there", [("fees.return", True), ("a.b.c", True), ("list.1.x", True), ("list.2.x", False), ("a.x", False), ("list.x", False), ("n", True)])
def test_json_keys(key, there):
    text = '{"fees.return": 4, "a": {"b.c": 1}, "list": [{}, {"x": 1}], "n": null}'
    assert (L.value("c.json", text, key) is not L.MISSING) is there


def test_map_with_tabs_spaces_and_large_files(repo):
    repo.write("fee x.json", '{"a": 1}')
    repo.write("big.json", '{"a": "' + "x" * L.LARGEST + '"}')
    repo.write("rules.map", "fee x.json#a RET-1, RET-2\nfee x.json#a\tRET-3\nbig.json#a  RET-4\n")
    found, problems = names(repo)
    assert problems == [] and {r for r, _, _ in found} == {"RET-1", "RET-2", "RET-3", "RET-4"}


def test_functions_are_found_in_every_kind_of_block():
    code = ("def a():\n    try:\n        def b(): pass\n    except E:\n        def c(): pass\n    else:\n        def d(): pass\n    finally:\n        def e(): pass\n"
            "if x:\n    pass\nelif y:\n    def f(): pass\nfor i in z:\n    def g(): pass\nelse:\n    class H:\n        async def i(self): pass\n"
            "with w:\n    while v:\n        def j(): pass\nmatch m:\n    case 1:\n        def k(): pass\nl = lambda: 1\n")
    assert [d[2] for d in L.functions(code)] == ["a", "a.b", "a.c", "a.d", "a.e", "f", "g", "H", "H.i", "j", "k"]
