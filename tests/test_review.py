"""`standingrule review`: which rules does a change touch?"""
import subprocess
import time

import pytest

from standingrule import links as L
from standingrule import review


def commit(repo, text="x"):
    subprocess.run(["git", "-C", str(repo.root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", text], check=True)


CODE = "# rule: RET-1\ndef days(zone):\n    base = 14\n    return base\n\n\ndef label(name):\n    return name.upper()\n"


@pytest.fixture
def shop(repo):
    repo.page("RET-1")
    repo.page("FEE-2", header="Status: approved | Owner: Sales")
    repo.write("app.py", CODE)
    repo.write("fees.json", '{"small": 4,\n "other": 1}')
    repo.write("rules.map", "fees.json#small FEE-2\n")
    repo.write("tests/test_app.py", "# rule: RET-1\ndef test_days():\n    assert 14\n")
    commit(repo)
    return repo


def run(repo, *args):
    status, out = repo.sr("review", *args)
    assert status == 0
    return out


def test_only_the_code_under_the_comment_counts(shop):
    shop.write("app.py", CODE.replace("upper", "lower"))
    assert "| [RET-1]" not in run(shop)
    shop.write("app.py", CODE.replace("base = 14", "base = 21"))
    out = run(shop)
    assert "[RET-1](records/RET-1.md) Return period | not confirmed by anybody; its page says: in effect | Service | code `days` in app.py." in out and "also linked" not in out and "FEE-2" not in out


def test_settings_are_compared_by_value(shop):
    shop.write("fees.json", '{"small": 4,\n "other": 2}')
    out = run(shop)
    assert "| FEE-2" not in out and "Changed elsewhere in files that also hold linked code: `fees.json` (FEE-2)" in out
    shop.write("fees.json", '{"small": 4.0,\n "other": 1}')
    assert "code `small` in fees.json" in run(shop)
    shop.write("fees.json", '{"small": 5, "other": 1}')
    assert "code `small` in fees.json" in run(shop)


def test_removed_links_pages_tests_and_new_files(shop):
    shop.write("app.py", CODE.replace("# rule: RET-1\n", ""))
    shop.write("tests/test_app.py", "# rule: RET-1\ndef test_days():\n    assert 21\n")
    shop.page("FEE-2", "Fee is 5.")
    shop.write("new.py", "# rule: RET-1\ndef more():\n    pass\n")
    shop.write("free.py", "x = 1\n")
    out = run(shop)
    assert "**link removed** from app.py" in out and "test `test_days` in tests/test_app.py" in out and "code `more` in new.py" in out
    assert "FEE-2" in out and "**page**" in out and "without a link to any rule: `free.py`" in out


def test_against_a_branch(shop):
    subprocess.run(["git", "-C", str(shop.root), "checkout", "-qb", "work"], check=True)
    shop.write("app.py", CODE.replace("14", "15"))
    commit(shop, "work")
    assert "No linked code, page or confirmation was changed" in run(shop, "--base", "HEAD") and "RET-1" in run(shop, "--base", "HEAD^1")


def test_bad_base(shop):
    status, out = shop.sr("review", "--base=--output=x")
    assert status == 2 and "no such commit" in out and not (shop.root / "x").exists()


def test_a_constant_or_helper_that_the_linked_code_uses(shop):
    code = 'GRACE = {\n    "7": 16,\n}\nOTHER = 1\n\n\ndef helper(x):\n    return x\n\n\n# rule: RET-1\ndef days(zone):\n    return helper(GRACE.get(zone, 14))\n'
    shop.write("app.py", code)
    commit(shop)
    shop.write("app.py", code.replace("16", "21"))
    assert "`GRACE`, used by `days` in app.py" in run(shop, "--base", "HEAD")
    shop.write("app.py", code.replace("return x", "return x + 1"))
    assert "`helper`, used by `days` in app.py" in run(shop, "--base", "HEAD")
    shop.write("app.py", code.replace("OTHER = 1", "OTHER = 2"))
    out = run(shop, "--base", "HEAD")
    assert "| [RET-1]" not in out and "Changed elsewhere in files that also hold linked code: `app.py` (RET-1)" in out


def test_a_deleted_page(shop):
    (shop.root / "records/RET-1.md").unlink()
    assert "| RET-1 | no page | - | **page removed**. |" in run(shop)


def test_a_renamed_page_is_not_removed(shop):
    (shop.root / "records/RET-1.md").rename(shop.root / "records/returns.md")
    out = run(shop)
    assert "removed" not in out and "[RET-1](records/returns.md)" in out


def test_confirmations_show(shop):
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert "confirmed by Kim Berg on 2026-12-27." in run(shop)
    lock = shop.read("rules.lock")
    shop.write("rules.lock", lock.replace("RET-1 ", "RET-1@3 "))
    commit(shop)
    shop.write("rules.lock", lock)
    assert "(**before: version 3**)" in run(shop, "--base", "HEAD")
    (shop.root / "rules.lock").unlink()
    assert "**confirmation removed**" in run(shop, "--base", "HEAD")


@pytest.mark.parametrize("new,said", [
    ("# fees.json#small FEE-2\n", "**link removed** from fees.json#small"), ("fees.json#small FEE-2@2\n", "link to fees.json#small now says version 2"),
    ("fees.json#small FEE-2, RET-1\n", "link to fees.json#small added"), ("./fees.json#small   FEE-2 # why\n", "No linked code, page or confirmation was changed"),
])
def test_changes_in_the_map(shop, new, said):
    shop.write("rules.map", new)
    assert said in run(shop)


def test_map_path_with_a_dot(shop):
    shop.write("rules.map", "./fees.json#small FEE-2\n")
    commit(shop)
    shop.write("fees.json", '{"small": false, "other": 1}')
    commit(shop)
    shop.write("fees.json", '{"small": 0, "other": 1}')
    assert "code `small` in fees.json" in run(shop, "--base", "HEAD")


@pytest.mark.parametrize("above", ["int ", "char *", "char *\n", "static\nvoid ", "static void\n", "#ifdef A\nint "])
def test_two_functions_in_one_c_file_are_two_places(shop, above):
    body = lambda name, n: f"// rule: RET-1\n{above}{name}(int a,\n    int b)\n{{\n  int x;\n\n  return {n};\n}}\n"
    shop.write("ret.c", body("shop_days", 14) + "\n" + body("web_days", 14))
    commit(shop)
    shop.write("ret.c", body("shop_days", 14) + "\n" + body("web_days", 21))
    out = run(shop, "--base", "HEAD")
    assert "code `web_days` in ret.c" in out and "`shop_days` in ret.c" in out.split("also linked, not changed here")[1]


@pytest.mark.parametrize("name,text,first,last", [
    ("a.js", "// rule: R-1\nfunction a() {\n  if (x) {\n    y()\n  }\n}\n\nfunction b() {}\n", 1, 6),
    ("a.js", "function a() {\n  // rule: R-1\n  const x = f(\n    2)\n  return x\n}\n", 2, 4),
    ("A.java", "class A {\n  // rule: R-1\n  @Override\n  public int f() {\n    return 1;\n  }\n\n  int g() {}\n}\n", 2, 6),
    ("a.sql", "-- rule: R-1\nCREATE VIEW v AS\nSELECT 1\nFROM t;\nSELECT 2;\n", 1, 4),
    ("a.py", "FEE = 3  # rule: R-1\nX = 2\n", 1, 1), ("a.py", "# rule: R-1\nFEE = 3\nX = 2\n", 1, 2),
    ("a.py", "@x\ndef f():\n    # rule: R-1\n    a = 1\n    return a\nb = 2\n", 1, 5),
    ("a.js", "// rule: R-1\n// islands\nfunction f() {\n  return 1;\n}\n", 1, 5), ("a.js", "/**\n * rule: R-1\n */\nfunction f() {\n  return 1;\n}\n", 2, 6),
    ("a.py", "# rule: R-1\n# islands\ndef f():\n    return 1\nx = 1\n", 1, 4), ("a.js", "if (x) { // rule: R-1\n  y = 1;\n}\nz()\n", 1, 3),
    ("a.sql", "-- rule: R-1\nCREATE FUNCTION f() AS $$\nBEGIN\n  a := 1;\n  RETURN 2;\nEND $$;\nCREATE VIEW v AS SELECT 1;\n", 1, 6),
    ("a.yml", "# rule: R-1\nfees:\n- name: small\n  amount: 4\nother: 1\n", 1, 4),
    ("A.java", "class A {\n  // rule: R-1\n  @Cache(\n    ttl = 3\n  )\n  int f() {\n    return 1;\n  }\n  int g() {}\n}\n", 2, 8),
    ("a.py", "class C:\n    @property\n    def x(self):\n        a = 1\n        # rule: R-1\n        return a\n    @x.setter\n    def x(self, v):\n        pass\n", 2, 6),
    ("a.js", "// rule: R-1\nfunction f() {\n  const q = `\nselect 1 {}\n`;\n  return q;\n}\nz()\n", 1, 7),
    ("a.c", "// rule: R-1\nint f(void)\n{\n#ifdef X\n  g(\"}\");\n#endif\n  return 1;\n}\nint h;\n", 1, 8),
    ("a.js", "// rule: R-1\nconst A = 1;\nfunction g() {\n}\n", 1, 2), ("a.js", "if (a) {\n  // rule: R-1\n  x = 1;\n}\ny = 2;\n", 2, 3),
    ("a.js", "/* rule: R-1\n   islands\n*/\nfunction f() {\n  return 1;\n}\n", 1, 6), ("a.js", "/*\n   rule: R-0\n   * rule: R-1\n   islands\n*/\nfunction f() {\n  return 1;\n}\n", 3, 8),
    ("a.sql", "-- rule: R-1\nCREATE FUNCTION f() AS $b$\nBEGIN\ndrop table if exists t;\n  RETURN 2;\nEND $b$;\nCREATE VIEW v AS SELECT 1;\n", 1, 6),
    ("a.sql", "-- rule: R-1\nCREATE PROCEDURE f AS\nBEGIN\nIF a THEN\nx := CASE WHEN b THEN 1 END;\nEND IF;\ndrop table t;\nEND;\nCREATE VIEW v AS SELECT 1;\n", 1, 8),
    ("a.sql", "-- rule: R-1\nCREATE FUNCTION f() RETURNS int LANGUAGE sql\nRETURN 1;\nCREATE VIEW v AS SELECT 1;\n", 1, 3),
    ("a.js", "// rule: R-1\nfunction f() {\n  const a = /}/;\n  const q = `\nx\n`;\n  return q;\n}\nz()\n", 1, 8),
    ("a.c", "// rule: R-1\nchar *\nmake(const char *a, int b)\n{\n  int x;\n\n  x = 1;\n  return x;\n}\n\nint other(void)\n{\n  return 2;\n}\n", 1, 9),
    ("a.c", "// rule: R-1\nstatic\nvoid make(int a)\n{\n  int x;\n\n  x = 1;\n  return x;\n}\n\nint other(void)\n{\n  return 2;\n}\n", 1, 9),
    ("a.c", "// rule: R-1\nstatic void\nmake (int a,\n      int b)\n{\n  int x;\n\n  x = 1;\n  return x;\n}\n\nint other(void)\n{\n  return 2;\n}\n", 1, 10),
    ("a.c", "// rule: R-1\n#ifdef A\n/* text */\nint make(int a)\n{\n  int x;\n\n  x = 1;\n  return x;\n}\n\nint other(void)\n{\n  return 2;\n}\n", 1, 10),
    ("a.c", "// rule: R-1\n#if defined(A) && B\nstatic int\nmake(int a)\n{\n  int x;\n\n  x = 1;\n  return x;\n}\n\nint other(void)\n{\n  return 2;\n}\n", 1, 10),
    ("a.c", "// rule: R-1\nint limit = 14;\nint f(int a)\n{\n  return 1;\n}\n", 1, 2), ("a.h", "// rule: R-1\n#ifndef LIMIT\n#define LIMIT 14\n#endif\nint f(int a)\n{\n}\n", 1, 3),
    ("a.c", "// rule: R-1\nBEGIN_DECLS\n\nint f(int a)\n{\n}\n", 1, 2), ("a.h", "// rule: R-1\nextern int\nf(int a);\nint c;\n", 1, 3), ("a.rb", "# rule: R-1\nx\nf(1)\ny\n", 1, 2),
    ("a.go", "// rule: R-1\nfunc F() int {\n\treturn 1\n}\nfunc G() {}\n", 1, 4),
])
def test_extent(repo, name, text, first, last):
    repo.write(name, text)
    link, = L.scan(repo.root, "records").links
    assert review.extent(text, link) == (first, last)


@pytest.mark.parametrize("name,test", [("tests/a.py", True), ("src/test_a.py", True), ("a/b_test.go", True), ("x.spec.ts", True), ("src/OrderTest.java", True), ("e2e/buy.ts", True),
                                       ("openapi.spec.yaml", False), ("src/spec/fees.py", False), ("a/b.spec.js", True), ("src/latest.py", False), ("src/contest.go", False), ("app/checkout.py", False), ("attestation/a.py", False)])
def test_what_counts_as_a_test(name, test):
    assert L.is_test(name) is test


def test_report_separates_code_and_tests(shop):
    shop.write("app.py", "x = 1\n")
    out = shop.sr("report")[1]
    assert "| Service | no link | `tests/test_app.py` test_days | **never** |" in out and "1 of 2 rules in effect are linked to code" in out


@pytest.mark.parametrize("line,names", [
    ("GRACE = 21", ["GRACE"]), ('RATES["x"] = 3', ["RATES"]), ("LIMIT += 1", ["LIMIT"]), ("A, B = 1, 2", ["A", "B"]), ("limit: int = 3", ["limit"]),
    ("    private static final int GRACE = 21;", ["GRACE"]), ("static final Map<String, List<Integer>> RATES = x();", ["RATES"]), ("export const FEE: number = 4;", ["FEE"]),
    ("def f(a=1):", ["f"]), ("fee := 3", ["fee"]), ("config.limit = 3", ["config"]), ("if x >= 3:", []), ("import x", []), ("", []),
])
def test_names_that_a_line_defines(line, names):
    assert review._names(line) == names


@pytest.mark.parametrize("name,code,old,new,said", [
    ("a.py", "class Refund:\n    GRACE = 16\n\n    # rule: RET-1\n    def days(self):\n        return self.GRACE\n\n    def other(self):\n        days = 1\n        return days\n", "GRACE = 16", "GRACE = 21", "`GRACE`, used by `Refund.days` in a.py"),
    ("A.java", "class Refund {\n  private static final int GRACE = 16;\n\n  // rule: RET-1\n  int days() {\n    return GRACE;\n  }\n}\n", "= 16", "= 21", "`GRACE`, used by `days` in A.java"),
    ("b.py", 'RATES = {}\nRATES["x"] = 3\n\n\n# rule: RET-1\ndef days():\n    return RATES["x"]\n', "= 3", "= 4", "`RATES`, used by `days` in b.py"),
])
def test_constants_in_classes(shop, name, code, old, new, said):
    shop.write(name, code)
    commit(shop)
    shop.write(name, code.replace(old, new))
    assert said in run(shop, "--base", "HEAD")


def test_a_local_variable_with_the_same_name_is_not_a_hit(shop):
    code = "# rule: RET-1\ndef days():\n    x = 1\n    return x\n\n\ndef other():\n    x = 5\n    return x\n"
    shop.write("a.py", code)
    commit(shop)
    shop.write("a.py", code.replace("x = 5", "x = 6"))
    out = run(shop, "--base", "HEAD")
    assert "| [RET-1]" not in out and "Whether linked code is affected needs a look" in out and "No linked code" not in out


def test_a_setting_that_is_gone(shop):
    shop.write("fees.json", '{"other": 1}')
    assert "code `small` in fees.json (**gone**)" in run(shop)
    (shop.root / "fees.json").unlink()
    assert "code `small` in fees.json (**gone**)" in run(shop)


def test_two_files_with_a_similar_name(shop):
    for name in ("fees.py", "src/fees.py"):
        shop.write(name, "X = 1\n\n\n# rule: RET-1\ndef days():\n    return 1\n")
    commit(shop)
    shop.write("fees.py", "Y = 1\n\n\n# rule: RET-1\ndef days():\n    return 1\n")
    shop.write("src/fees.py", "X = 1\n\n\n# rule: RET-1\ndef days():\n    return 2\n")
    out = run(shop, "--base", "HEAD")
    assert "code `days` in src/fees.py" in out and "linked code: `fees.py` (RET-1)" in out


def test_utf16_and_files_git_calls_binary(shop):
    sql = "-- rule: RET-1\nCREATE VIEW v AS SELECT 16;\n"
    (shop.root / "v.sql").write_bytes(sql.encode("utf-16"))
    shop.write("w.sql", sql)
    shop.write(".gitattributes", "w.sql binary\n")
    commit(shop)
    (shop.root / "v.sql").write_bytes(sql.replace("16", "21").encode("utf-16"))
    shop.write("w.sql", sql.replace("16", "21"))
    out = run(shop, "--base", "HEAD")
    assert "`v` in v.sql" in out and "`v` in w.sql" in out and "link removed" not in out


def test_page_folder_with_a_slash_and_a_changed_id(shop):
    shop.write("rules.json", '{"pages": "records/"}')
    shop.write("records/old.txt", "# OLD-1: Gone\n\nText.\n")
    commit(shop)
    (shop.root / "records/old.txt").unlink()
    shop.write("records/RET-1.md", shop.read("records/RET-1.md").replace("RET-1", "RET-9"))
    out = run(shop, "--base", "HEAD")
    assert "| OLD-1 | no page | - | **page removed**" in out and "| RET-1 | no page | - | **page removed**" in out and "[RET-9]" in out


def test_long_lines_and_long_files_take_no_time(shop):
    shop.write("big.js", "class A {\n" + "  x = 1;\n" * 30000 + "  // rule: RET-1\n  f() { return 1; }\n}\n" + "a = " + "word " * 100000 + "\n// rule: RET-1\nb " + "word  " * 100000 + "\n")
    commit(shop)
    shop.write("big.js", shop.read("big.js").replace("x = 1", "x = 2"))
    started = time.time()
    run(shop, "--base", "HEAD")
    assert time.time() - started < 10


@pytest.mark.parametrize("name,special", [(x, True) for x in ("AGENTS.md", "svc/CLAUDE.md", "AGENTS.override.md", ".codex/config.toml", ".gemini/settings.json", ".cursorrules", "web/.mcp.json", ".junie/AGENTS.md", ".junie/notes.md", "rules.json",
                                                                 "tools/standingrule.pyz", "tools/standingrule-check.sh", ".github/workflows/rules.yml", ".gitlab-ci.yml", "bitbucket-pipelines.yml", "azure-pipelines-rules.yml", "Jenkinsfile", ".github/CODEOWNERS")]
                         + [(x, False) for x in ("app/agents.py", "docs/claude-notes.md", "config/rules.json.txt", "tools/other.sh")])
def test_what_agents_load_and_what_decides_about_the_check_is_named(name, special):
    from standingrule.review import FOR_AGENTS
    assert bool(FOR_AGENTS.fullmatch(name)) == special


def test_a_changed_page_names_the_code_to_look_at(shop):
    shop.page("RET-1", "Everybody has 21 days.")
    out = shop.sr("review")[1]
    assert "**also linked, not changed here:** `days` in app.py" in out and "It does not see what the code does." in out
