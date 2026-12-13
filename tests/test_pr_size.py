"""The PR size budget counts what a reviewer has to read, nothing else."""

from __future__ import annotations

import pytest

from conftest import load

size = load("templates/_shared/skills/ship-pr/scripts/pr_size.py", "pr_size")


@pytest.mark.parametrize("path", [
    "uv.lock", "web/package-lock.json", "pnpm-lock.yaml", "Cargo.lock", "poetry.lock",
    "tests/fixtures/report.json", ".agents/evals/cases/x/files/app/main.py",
    ".agents/evals/cases/_fixture/app/main.py", "tests/fixture/data.json",
    "src/__snapshots__/view.test.tsx.snap", "tests/golden/out.txt",
    "vendor/lib/a.go", "web/dist/app.min.js",
])
def test_excludes_what_nobody_reviews_line_by_line(path):
    assert size.excluded(path)


@pytest.mark.parametrize("path", ["src/app.py", "web/src/App.tsx", "tests/test_app.py", "README.md"])
def test_counts_code_tests_and_docs(path):
    assert not size.excluded(path)


def z(*records):
    """Build `git diff --numstat -z` output: renames are 'a\td\t\0old\0new\0'."""
    out = ""
    for r in records:
        if len(r) == 4:
            a, d, old, new = r
            out += f"{a}\t{d}\t\0{old}\0{new}\0"
        else:
            a, d, path = r
            out += f"{a}\t{d}\t{path}\0"
    return out


def test_measures_reviewable_lines_and_files():
    numstat = z(("10", "5", "src/app.py"), ("300", "0", "uv.lock"), ("-", "-", "logo.png"),
                ("2", "1", "tests/test_app.py"))
    m = size.measure(numstat, max_lines=400, max_files=25)
    assert (m["lines"], m["files"], m["excluded_files"]) == (18, 2, 2)
    assert m["within_budget"]


def test_over_budget_names_the_largest_files():
    numstat = z(*[("40", "0", f"src/m{i}.py") for i in range(12)])
    m = size.measure(numstat, max_lines=400, max_files=25)
    assert not m["within_budget"] and m["lines"] == 480
    assert m["largest"][0] == {"path": "src/m0.py", "lines": 40}


def test_too_many_files_is_over_budget_even_when_small():
    numstat = z(*[("1", "0", f"src/m{i}.py") for i in range(26)])
    assert not size.measure(numstat, max_lines=400, max_files=25)["within_budget"]


def test_extra_excludes_apply():
    numstat = z(("500", "0", "docs/api/generated.md"), ("500", "0", "test-data.txt"))
    assert size.measure(numstat, max_lines=400, max_files=25,
                        extra=["docs/api/**", "**/test-data.txt"])["within_budget"]


def test_renames_use_the_destination_and_pure_renames_cost_nothing():
    numstat = z(("0", "0", "src/old.py", "src/new.py"),
                ("4", "1", "tests/data.json", "tests/fixtures/data.json"),
                ("3", "2", "src/a.py", "src/pkg/a.py"))
    m = size.measure(numstat, max_lines=400, max_files=25)
    assert (m["lines"], m["files"]) == (5, 1)
    assert m["largest"] == [{"path": "src/pkg/a.py", "lines": 5}]
    assert m["excluded_files"] == 2  # the pure rename is reported, not dropped


def test_a_path_containing_a_tab_is_still_counted():
    m = size.measure(z(("7", "0", "src/odd\tname.py")), max_lines=400, max_files=25)
    assert m["largest"] == [{"path": "src/odd\tname.py", "lines": 7}]


def test_any_failure_is_exit_2_with_an_error(monkeypatch, capsys):
    def boom(*_a, **_k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(size.subprocess, "run", boom)
    monkeypatch.setattr(size.sys, "argv", ["pr_size.py"])
    assert size.main() == 2
    assert "error" in capsys.readouterr().out


def patch(*files):
    """Build `git diff -U0` output, one section per (path, added, deleted) in
    numstat order; added and deleted are lists of line contents."""
    out = ""
    for path, added, deleted in files:
        out += f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
        if deleted:
            out += f"@@ -1,{len(deleted)} +0,0 @@\n" + "".join(f"-{d}\n" for d in deleted)
        if added:
            out += f"@@ -0,0 +1,{len(added)} @@\n" + "".join(f"+{a}\n" for a in added)
    return out


BODY = [f"    x{i} = compute({i})" for i in range(300)]


def test_a_pure_move_between_files_counts_nothing():
    numstat = z(("0", "300", "src/big.py"), ("300", "0", "src/big/part.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], BODY), ("src/big/part.py", BODY, [])))
    assert (m["lines"], m["files"], m["moved_lines"]) == (0, 0, 600)
    assert m["within_budget"]
    assert m["moved"] == [{"path": "src/big.py", "moved": 300},
                          {"path": "src/big/part.py", "moved": 300}]


def test_a_moved_block_with_one_edited_line_counts_that_line():
    edited = BODY[:150] + ["    x150 = compute(150) + 1"] + BODY[151:]
    numstat = z(("0", "300", "src/big.py"), ("300", "0", "src/big/part.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], BODY), ("src/big/part.py", edited, [])))
    assert (m["lines"], m["moved_lines"]) == (2, 598)
    assert m["largest"] == [{"path": "src/big.py", "lines": 1}, {"path": "src/big/part.py", "lines": 1}]


def test_a_move_ignores_leading_whitespace_but_counts_new_glue():
    dedented = [line.lstrip() for line in BODY]
    numstat = z(("0", "300", "src/big.py"), ("302", "0", "src/part.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], BODY),
                                 ("src/part.py", ["class Part:", "    pass"] + dedented, [])))
    assert (m["lines"], m["moved_lines"]) == (2, 600)


def test_a_rename_with_edits_is_counted_as_today():
    numstat = z(("3", "2", "src/a.py", "src/pkg/a.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/pkg/a.py", ["n1", "n2", "n3"], ["o1", "o2"])))
    assert (m["lines"], m["files"], m["moved_lines"]) == (5, 1, 0)


def test_without_moves_the_counts_are_unchanged():
    numstat = z(("10", "5", "src/app.py"), ("300", "0", "uv.lock"), ("-", "-", "logo.png"))
    p = patch(("src/app.py", [f"a{i}" for i in range(10)], [f"d{i}" for i in range(5)]),
              ("uv.lock", [f"l{i}" for i in range(300)], []), ("logo.png", [], []))
    with_patch = size.measure(numstat, max_lines=400, max_files=25, patch=p)
    without = size.measure(numstat, max_lines=400, max_files=25)
    assert with_patch["lines"] == without["lines"] == 15
    assert with_patch["moved_lines"] == without["moved_lines"] == 0


def test_lines_in_excluded_files_never_pair_as_moves():
    numstat = z(("0", "300", "src/big.py"), ("300", "0", "tests/fixtures/big.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], BODY), ("tests/fixtures/big.py", BODY, [])))
    assert (m["lines"], m["moved_lines"]) == (300, 0)


def test_a_patch_that_does_not_line_up_with_numstat_finds_no_moves():
    numstat = z(("0", "300", "src/big.py"), ("300", "0", "src/part.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], BODY)))
    assert (m["lines"], m["moved_lines"], m["move_check"]) == (600, 0, "disagree")


def test_blank_lines_and_stray_boilerplate_never_pair():
    # Review of #195: blanks and a lone `}` used to pair across files.
    added = ["", "", "}", "new_a()", "", "}", "new_b()"]
    deleted = ["", "", "", "}", "old()"]
    numstat = z(("7", "0", "src/a.py"), ("0", "5", "src/b.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/a.py", added, []), ("src/b.py", [], deleted)))
    assert (m["lines"], m["moved_lines"], m["move_check"]) == (12, 0, "ok")


def test_a_run_shorter_than_min_run_does_not_pair():
    short = BODY[:size.MIN_RUN - 1]
    numstat = z(("0", str(len(short)), "src/big.py"), (str(len(short)), "0", "src/part.py"))
    m = size.measure(numstat, max_lines=400, max_files=25,
                     patch=patch(("src/big.py", [], short), ("src/part.py", short, [])))
    assert m["moved_lines"] == 0


def test_without_a_patch_the_move_check_is_off():
    m = size.measure(z(("3", "2", "src/a.py")), max_lines=400, max_files=25)
    assert m["move_check"] == "off"


def test_main_reads_the_patch_and_reports_moves(monkeypatch, capsys):
    numstat = z(("0", "300", "src/big.py"), ("300", "0", "src/part.py"))
    p = patch(("src/big.py", [], BODY), ("src/part.py", BODY, []))

    class Run:
        def __init__(self, out):
            self.returncode, self.stdout, self.stderr = 0, out, ""

    monkeypatch.setattr(size.subprocess, "run",
                        lambda cmd, **_k: Run(numstat if "--numstat" in cmd else p))
    monkeypatch.setattr(size.sys, "argv", ["pr_size.py"])
    assert size.main() == 0
    assert '"moved_lines": 600' in capsys.readouterr().out


def test_numstat_and_patch_use_the_same_context(monkeypatch, capsys):
    # A different -U can pair different lines (seen splitting a 1,700-line
    # file: 16/178 with the default context, 17/179 at -U0), and a count
    # mismatch voids every move.
    seen = []

    class Run:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **_k):
        seen.append(cmd)
        return Run()

    monkeypatch.setattr(size.subprocess, "run", run)
    monkeypatch.setattr(size.sys, "argv", ["pr_size.py"])
    size.main()
    assert len(seen) == 2 and all("diff.context=0" in cmd for cmd in seen)
    numstat = next(cmd for cmd in seen if "--numstat" in cmd)
    assert not any(f.startswith("-U") for f in numstat)  # -U implies a patch
    # Same textconv on both, or a converted file voids every move (#195).
    assert not any("--no-textconv" in cmd for cmd in seen)
