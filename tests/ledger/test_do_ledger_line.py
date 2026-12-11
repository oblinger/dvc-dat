"""`x TARGET ...` in a ledger project, called in this process (`do._do_argv` with the project's config): each
refusal's message and exit code, and `--dry-run`'s line. `tests/test_cli.py` runs the same command lines as
processes; here nothing is run or sealed, so the ledger stays empty.
"""

import json

import pytest

from dvc_dat import do
from dvc_dat.ledger import Checkout, Ledger


@pytest.fixture
def project(tmp_path, envbox, monkeypatch):
    """`<tmp>/proj`: a config naming its ledger and mounting `fns/` as `mnt.proj`, the repo checked out there."""
    monkeypatch.delenv("DAT_LEDGER", raising=False)
    root = tmp_path / "proj"
    (root / "fns").mkdir(parents=True)
    (root / "fns" / "work.py").write_text("from dvc_dat import dat\n\n\n@dat.fn\ndef double(rev, *, n: int) -> dict:\n"
                                          "    return {'n': 2 * n}\n")
    (root / "fns" / "specs.yaml").write_text(
        "plain:\n  dat:\n    do: mnt.proj.work.double\n    kwargs: {n: 1}\n"
        "maincall:\n  main: mnt.proj.work.double\n  n: 3\n"
        "neither:\n  title: no dat and no main\n")
    (root / ".datconfig.yaml").write_text("root: led\ndefault: root\nnamespace: ledger\n"
                                          "mounts:\n  mnt.proj: fns\n")
    Ledger(root / "led", create=True)
    envbox.set(code={**envbox.env.code, "proj": Checkout(None, "abc1234", False, root)})
    return root


def x(project, *args, capsys):
    code = do._do_argv(["x", *args], project / ".datconfig.yaml")
    out = capsys.readouterr()
    return code, out.out.strip(), out.err.strip()


def test_help_and_version_need_no_target(project, capsys):
    code, out, _ = x(project, capsys=capsys)
    assert code == 0 and "SYNOPSIS" in out
    code, out, _ = x(project, "--help", capsys=capsys)
    assert code == 0 and "SYNOPSIS" in out
    from dvc_dat import __version__
    assert x(project, "--version", capsys=capsys)[:2] == (0, __version__)


def test_flags_without_a_target(project, capsys):
    code, _, err = x(project, "--dry-run", capsys=capsys)
    assert code == 1 and err == "run: no TARGET given; `x --help` for usage"
    code, out, _ = x(project, "--usage", capsys=capsys)
    assert code == 0 and "SYNOPSIS" in out


@pytest.mark.parametrize("args, err", [
    (("mnt.proj.work.double", "--set", "n=1"), "--set was removed in dvc-dat 3.0"),
    (("mnt.proj.work.double", "--json"), "--json was removed in dvc-dat 3.0"),
    (("mnt.proj.work.double", "--bogus"), "unknown option '--bogus'"),
    (("--list", "a", "b"), "--list takes at most one PREFIX"),
    (("--info", "extra"), "--info takes no arguments"),
])
def test_a_malformed_line_is_one_line_on_stderr_and_exit_1(project, capsys, args, err):
    code, _, got = x(project, *args, capsys=capsys)
    assert code == 1 and got.startswith("run: ") and err in got


def test_positional_arguments_are_refused_through_the_ledger(project, capsys):
    code, _, err = x(project, "mnt.proj.work.double", "3", capsys=capsys)
    assert code == 1 and "takes keywords only (KEY=VALUE); got ['3']" in err


def test_a_target_that_does_not_load_exits_2(project, capsys):
    code, _, err = x(project, "mnt.proj.nothing.here", capsys=capsys)
    assert code == 2 and err.startswith("run: cannot load 'mnt.proj.nothing.here': ")


def test_a_spec_file_that_is_not_a_mapping_is_refused(project, capsys, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("- 1\n- 2\n")
    code, _, err = x(project, str(bad), capsys=capsys)
    assert code == 1 and err == f"run: {bad}: a spec is a mapping, not list"


def test_a_spec_with_neither_dat_nor_main_is_refused(project, capsys, tmp_path):
    code, _, err = x(project, "mnt.proj.specs.neither", capsys=capsys)
    assert code == 1 and "a spec run through the ledger is a dat spec" in err
    f = tmp_path / "neither.json"
    f.write_text(json.dumps({"title": "t"}))
    assert x(project, str(f), capsys=capsys)[0] == 1


def test_a_function_takes_keywords_not_spec_edits(project, capsys):
    code, _, err = x(project, "mnt.proj.work.double", "dat.title=T", capsys=capsys)
    assert code == 1 and "a dotted key, +, ++ or ~ edits a dat spec" in err
    code, _, err = x(project, "mnt.proj.specs.maincall", "maincall.extra=1", capsys=capsys)
    assert code == 1 and "edits a dat spec" in err


def test_hydra_grammar_on_a_function_is_refused(project, capsys):
    pytest.importorskip("hydra")                                # the base install refuses `+` itself
    code, _, err = x(project, "mnt.proj.specs.maincall", "+extra=1", capsys=capsys)
    assert code == 1 and "edits a dat spec" in err


def test_dry_run_of_a_function_prints_the_call_and_runs_nothing(project, capsys):
    code, out, err = x(project, "mnt.proj.work.double", "n=4", "alias=four", "--dry-run", capsys=capsys)
    assert (code, err) == (0, "")
    assert out == "rev.run('mnt.proj.work.double', n=4), then named 'four'"
    assert Ledger(project / "led").at().id <= 1                    # the config's mount rows at most


def test_dry_run_of_a_main_spec_merges_the_line_over_the_file(project, capsys):
    code, out, _ = x(project, "mnt.proj.specs.maincall", "n=5", "--dry-run", capsys=capsys)
    assert code == 0 and out == "rev.run('mnt.proj.work.double', n=5)"


def test_dry_run_of_a_dat_spec_prints_the_spec_it_would_run(project, capsys):
    code, out, _ = x(project, "mnt.proj.specs.plain", "n=7", "--dry-run", capsys=capsys)
    lines = out.splitlines()
    assert code == 0 and lines[0].startswith("rev.run('mnt.proj.specs.plain')  with the spec updated by ")
    assert "do: mnt.proj.work.double" in out and "n: 7" in out


@pytest.fixture
def runs(monkeypatch):
    """Every `Rev.run` call as `(target, keywords)`; each is a hit, so nothing runs."""
    from types import SimpleNamespace

    from dvc_dat.ledger.rev import Rev

    calls = []

    def run(self, target, /, **kw):
        calls.append((target, kw))
        return SimpleNamespace(preds={})
    monkeypatch.setattr(Rev, "run", run)
    return calls


@pytest.mark.parametrize("word, key, value", [("clean=true", "clean", True), ("path=out", "path", "out"),
                                              ("seal=x", "seal", "x"), ('kwargs={"a":1}', "kwargs", {"a": 1})])
def test_a_ledger_functions_key_never_binds_a_run_option(project, capsys, runs, word, key, value):
    code, _, err = x(project, "mnt.proj.work.double", "n=1", word, capsys=capsys)
    assert (code, err) == (0, "")
    assert runs == [("mnt.proj.work.double", {"seal": "get", "path": None, "kwargs": {"n": 1, key: value}})]


def test_a_dat_run_functions_key_named_like_a_run_option_is_refused(project, capsys, runs):
    (project / "fns" / "plain.py").write_text("def go(dat, clean=False):\n    dat.save()\n")
    code, _, err = x(project, "mnt.proj.plain.go", "clean=true", capsys=capsys)
    assert code == 1 and "cannot be named clean" in err and runs == []
    code, _, err = x(project, "mnt.proj.plain.go", 'kwargs={"a":1}', capsys=capsys)
    assert (code, err) == (0, "")                   # not one of rev.run's options: a key, as before
    assert runs == [("mnt.proj.plain.go", {"seal": "get", "path": None, "kwargs": {"a": 1}})]


def test_a_multirun_dry_run_prints_one_line_per_point(project, capsys):
    pytest.importorskip("hydra")                                # a sweep is Hydra's grammar
    code, out, _ = x(project, "mnt.proj.work.double", "n=1,2,3", "-m", "--dry-run", capsys=capsys)
    assert code == 0 and out.splitlines() == [f"rev.run('mnt.proj.work.double', n={n})" for n in (1, 2, 3)]


def test_a_dry_run_refuses_a_dat_run_functions_key_named_like_a_run_option(project, capsys, runs):
    (project / "fns" / "plain.py").write_text("def go(dat, clean=False):\n    dat.save()\n")
    code, out, err = x(project, "mnt.proj.plain.go", "clean=true", "--dry-run", capsys=capsys)
    assert code == 1 and "cannot be named clean" in err and out == "" and runs == []
