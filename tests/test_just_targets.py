"""`dvc_dat.just` in process: `declared`, `commands` over a namespace, `render`'s text, and `refresh`'s choice of
when to rewrite `.dat/targets.just`. `test_cli.py` runs the generated recipes through `just` itself.
"""

import os
import time
import types

import pytest

from dvc_dat import just


class LedgerNs:
    """A namespace that reads its commands off mounted files, as a ledger project's does."""

    def __init__(self, rows):
        self.rows = rows
        self._base_locations = {}

    def _commands(self):
        return list(self.rows)


DECL = {"args": "", "help": ""}


@pytest.mark.parametrize("spec, decl", [
    ({"command": True}, {"args": "", "help": ""}),
    ({"command": {"help": "h"}}, {"args": "", "help": "h"}),
    ({"command": {"args": "game=…", "help": "one\ntwo"}}, {"args": "game=…", "help": "one\ntwo"}),
    ({"command": False}, None),
    ({"main": "m.f"}, None),
    ("text", None),
    (3, None),
])
def test_declared(spec, decl):
    assert just.declared(spec) == decl


@pytest.mark.parametrize("cmd, match", [
    ({"other": 1}, "command is true or"),
    ("yes", "command is true or"),
    ({"args": 3}, "args and help are strings"),
    ({"help": "a" * (just.HELP_MAX + 1)}, "help is one or two"),
    ({"args": "a\nb", "help": "h"}, "args is one line"),
])
def test_declared_refuses_a_malformed_command(cmd, match):
    with pytest.raises((ValueError, TypeError), match=match):
        just.declared({"command": cmd}, "spec.here")


def test_a_class_is_never_a_command():
    class Marked:
        pass
    setattr(Marked, "__dat_command__", DECL)
    assert just.declared(Marked) is None
    assert just.declared(just.command(args="", help="h")(lambda: 0)) == {"args": "", "help": "h"}


def test_commands_of_a_ledger_namespace_skip_bad_names_and_collisions():
    ns = LedgerNs([("mnt.a.train", DECL, None), ("mnt.b.train", DECL, None), ("mnt.a.9bad", DECL, None),
                   ("mnt.a.eval-one", DECL, None)])
    found, skipped = just.commands(ns)
    assert found == {"train": ("mnt.a.train", DECL), "eval-one": ("mnt.a.eval-one", DECL)}
    assert skipped == ["mnt.b.train (train is also mnt.a.train)", "mnt.a.9bad (not a recipe name)"]


def test_render_writes_one_recipe_per_command_in_name_order():
    text = just.render({"zeta": ("mnt.z.zeta", {"args": "n=…", "help": 'say "hi"'}),
                        "alpha": ("mnt.a.alpha", DECL)})
    assert text.startswith(just._HEADER + just._ALLOW_DUP)
    assert text.index("alpha *args:") < text.index("zeta *args:")
    assert '[doc("n=…  say \\"hi\\"")]' in text
    assert "run 'mnt.z.zeta' \"$@\"" in text
    assert just._GENERATED.findall(text) == ["alpha", "zeta"]
    assert just._ALLOW_DUP not in just.render({}, allow_dup=False)


def test_quote_escapes_backslashes_quotes_and_newlines():
    assert just._quote('a\\b"c\nd') == '"a\\\\b\\"c\\nd"'


def test_is_generated_reads_the_body_render_writes():
    assert just._is_generated({"body": [["@\"x\" -f \"y\" run 'mnt.a.f' \"$@\""]]})
    assert not just._is_generated({"body": [["echo hi"]]}) and not just._is_generated({})


def test_refresh_needs_a_justfile_that_imports_the_targets(tmp_path):
    ns = LedgerNs([])
    assert just.refresh(ns, tmp_path, tmp_path / "justfile") is False
    (tmp_path / "justfile").write_text("hello:\n    echo hi\n")
    assert just.refresh(ns, tmp_path, tmp_path / "justfile") is False
    assert not (tmp_path / ".dat").exists()


def test_refresh_leaves_a_targets_file_newer_than_its_sources(tmp_path):
    (tmp_path / ".datconfig.yaml").write_text("dat_folders: data\n")
    (tmp_path / "justfile").write_text("import? '.dat/targets.just'\n")
    src = tmp_path / "specs.yaml"
    src.write_text("a: 1\n")
    target = tmp_path / ".dat" / "targets.just"
    target.parent.mkdir()
    target.write_text("old\n")
    future = time.time() + 60
    os.utime(target, (future, future))
    ns = LedgerNs([("mnt.a.f", DECL, src)])
    assert just.refresh(ns, tmp_path, tmp_path / "justfile") is False
    assert target.read_text() == "old\n"


def test_refresh_says_when_just_cannot_read_the_justfile(tmp_path, monkeypatch):
    (tmp_path / "justfile").write_text("import? '.dat/targets.just'\n")
    fake = tmp_path / "fake-just"
    fake.write_text("#!/bin/sh\necho 'cannot parse' >&2\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setenv("JUST", str(fake))
    with pytest.raises(RuntimeError, match="just --dump on .*cannot parse"):
        just.refresh(LedgerNs([]), tmp_path, tmp_path / "justfile")


def test_refresh_writes_the_targets_and_skips_hand_recipes(tmp_path, monkeypatch, capsys):
    (tmp_path / "justfile").write_text("import? '.dat/targets.just'\ntrain:\n    echo mine\n")
    fake = tmp_path / "fake-just"
    fake.write_text('#!/bin/sh\necho \'{"recipes": {"train": {"body": [["echo mine"]]}}}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("JUST", str(fake))
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "fns.py"
    src.write_text("")
    ns = LedgerNs([("mnt.a.train", DECL, src), ("mnt.a.score", {"args": "", "help": "h"}, src)])
    assert just.refresh(ns, tmp_path, tmp_path / "justfile") is True
    text = (tmp_path / ".dat" / "targets.just").read_text()
    assert just._GENERATED.findall(text) == ["score"]
    err = capsys.readouterr().err
    assert err == ("targets: .dat/targets.just (1 command(s)); skipped mnt.a.train (train is a recipe in the "
                   "justfile)\n")
    os.utime(tmp_path / ".dat" / "targets.just", (0, 0))          # stale: rewritten with the same text, touched
    assert just.refresh(ns, tmp_path, tmp_path / "justfile", err=types.SimpleNamespace(write=lambda s: None,
                                                                                        flush=lambda: None))
    assert (tmp_path / ".dat" / "targets.just").stat().st_mtime > 0


def test_a_justfile_setting_duplicates_itself_gets_no_second_setting(tmp_path, monkeypatch):
    (tmp_path / "justfile").write_text("set allow-duplicate-recipes\nimport? '.dat/targets.just'\n")
    fake = tmp_path / "fake-just"
    fake.write_text('#!/bin/sh\necho \'{"recipes": {}}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("JUST", str(fake))
    assert just.refresh(LedgerNs([]), tmp_path, tmp_path / "justfile", err=types.SimpleNamespace(write=lambda s: None, flush=lambda: None))
    assert just._ALLOW_DUP not in (tmp_path / ".dat" / "targets.just").read_text()
