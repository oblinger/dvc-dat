"""Names under a mount, resolved off the files (`ledger.namespace`): data files, module literals, functions, and
every refusal `_mounted` names; and `mounted_commands`, the commands read off a mounted tree without importing it.

A mounted module is never imported here: a value in it must be a literal, a function loads sandboxed, and anything
else is refused with the file and the name in the message.
"""

import textwrap

import pytest

from dvc_dat.ledger import Checkout, NotEvaluated
from dvc_dat.ledger.namespace import LedgerNamespace, mounted_commands


@pytest.fixture
def tree(L, envbox, tmp_path):
    """A repo `myrepo` checked out at `<tmp>/proj`, its `cfgs/` mounted as `mnt.cfg`."""
    root = tmp_path / "proj" / "cfgs"
    root.mkdir(parents=True)
    envbox.set(code={**envbox.env.code, "myrepo": Checkout(None, "abc1234", False, tmp_path / "proj")})
    with L.transaction(by="t") as t:
        t.ns.mount("mnt.cfg", root="cfgs", repo="myrepo")
    return root


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text))
    return p


def load(L, name):
    return L.at().ns.load(name)


# -- data files --------------------------------------------------------------------------------------------------


def test_a_data_file_and_a_key_inside_it(L, tree):
    write(tree, "games.yaml", "home: {team: G4, n: 3}\nlist: [1, 2]\n")
    write(tree, "sub/cut.json", '{"span": [0, 9], "deep": {"x": "y"}}')
    write(tree, "short.yml", "a: 1\n")
    assert load(L, "mnt.cfg.games") == {"home": {"team": "G4", "n": 3}, "list": [1, 2]}
    assert load(L, "mnt.cfg.games.home.team") == "G4"
    assert load(L, "mnt.cfg.sub.cut.deep.x") == "y"
    assert load(L, "mnt.cfg.short.a") == 1


@pytest.mark.parametrize("name, missing", [("mnt.cfg.games.away", "'away'"),
                                           ("mnt.cfg.games.home.coach", "'home.coach'"),
                                           ("mnt.cfg.games.list.first", "'list.first'")])
def test_a_key_missing_from_a_data_file_names_the_path_and_the_file(L, tree, name, missing):
    write(tree, "games.yaml", "home: {team: G4}\nlist: [1, 2]\n")
    with pytest.raises(KeyError, match=f"{missing} is missing from .*games.yaml"):
        load(L, name)


def test_two_files_answering_one_name_is_refused(L, tree):
    write(tree, "both.yaml", "a: 1\n")
    write(tree, "both.json", '{"a": 2}')
    with pytest.raises(KeyError, match="all answer to it"):
        load(L, "mnt.cfg.both.a")


def test_a_data_file_beside_a_module_of_the_same_name_is_refused(L, tree):
    write(tree, "twin.yaml", "a: 1\n")
    write(tree, "twin.py", "a = 2\n")
    with pytest.raises(KeyError, match="all answer to it"):
        load(L, "mnt.cfg.twin.a")


# -- module literals and the refusals ---------------------------------------------------------------------------


def test_a_literal_in_a_module_and_a_key_inside_it(L, tree):
    write(tree, "consts.py", """
        RATE = 0.5
        TABLE: dict = {"a": {"b": [1, 2]}}
        RATE = 0.25
    """)
    write(tree, "pkg/__init__.py", "NAME = 'pkg'\n")
    write(tree, "pkg/inner.py", "DEPTH = 2\n")
    assert load(L, "mnt.cfg.consts.RATE") == 0.25            # the last binding
    assert load(L, "mnt.cfg.consts.TABLE.a.b") == [1, 2]
    assert load(L, "mnt.cfg.pkg.NAME") == "pkg"
    assert load(L, "mnt.cfg.pkg.inner.DEPTH") == 2


def test_a_value_that_is_not_a_literal_is_refused(L, tree):
    write(tree, "computed.py", "import os\nHOME = os.environ['HOME']\n")
    with pytest.raises(TypeError, match="is not a literal; a mounted module is never imported here"):
        load(L, "mnt.cfg.computed.HOME")


def test_a_class_is_neither_a_function_nor_a_literal(L, tree):
    write(tree, "kinds.py", "class Thing:\n    pass\n")
    with pytest.raises(TypeError, match="is not a function or a literal"):
        load(L, "mnt.cfg.kinds.Thing")


def test_a_bare_annotation_is_not_a_value(L, tree):
    write(tree, "ann.py", "X: int\n")
    with pytest.raises(TypeError, match="is not a function or a literal"):
        load(L, "mnt.cfg.ann.X")


def test_a_module_itself_is_not_a_name(L, tree):
    write(tree, "consts.py", "RATE = 1\n")
    with pytest.raises(ImportError, match="is the module"):
        load(L, "mnt.cfg.consts")


def test_a_name_the_module_does_not_bind(L, tree):
    write(tree, "consts.py", "RATE = 1\n")
    with pytest.raises(ImportError, match="no 'MISSING' in"):
        load(L, "mnt.cfg.consts.MISSING")


def test_a_key_under_a_function_is_refused(L, tree):
    write(tree, "fns.py", "def f(rev):\n    return 1\n")
    with pytest.raises(KeyError, match="cfg.fns.f is a function"):
        load(L, "mnt.cfg.fns.f.inner")


def test_nothing_answering_under_the_mount(L, tree):
    with pytest.raises(ImportError, match="nothing answers to it under the mount"):
        load(L, "mnt.cfg.absent.thing")


def test_a_mount_whose_repo_has_no_checkout_is_not_evaluated(L, tree):
    with L.transaction(by="t") as t:
        t.ns.mount("mnt.far", root="x", repo="elsewhere")
    with pytest.raises(NotEvaluated, match="has no checkout in this environment"):
        load(L, "mnt.far.a")


# -- mount: its refusals --------------------------------------------------------------------------------------------


def test_mount_outside_a_transaction_is_refused(L):
    with pytest.raises(TypeError, match="t.ns.mount"):
        L.at().ns.mount("mnt.x", root="r", repo="testrepo")


@pytest.mark.parametrize("kw, error, match", [
    ({"at": "mnt.x", "root": "", "repo": "r"}, TypeError, "root is a non-empty str"),
    ({"at": "mnt.x", "root": 3, "repo": "r"}, TypeError, "root is a non-empty str"),
    ({"at": None, "root": "r", "repo": "r"}, TypeError, "at is a non-empty str"),
    ({"at": "mnt.x", "root": "r", "repo": "r", "extra": 1}, TypeError, "takes no extra"),
    ({"at": "mnt..x", "root": "r", "repo": "r"}, ValueError, "at is a dotted name"),
    ({"at": "mnt.a/b", "root": "r", "repo": "r"}, ValueError, "at is a dotted name"),
    ({"at": "mnt", "root": "r", "repo": "r"}, ValueError, "mnt"),
    ({"at": "other.x", "root": "r", "repo": "r"}, ValueError, "mnt"),
])
def test_mount_refuses_a_malformed_row(L, kw, error, match):
    with pytest.raises(error, match=match):
        with L.transaction(by="t") as t:
            rest = dict(kw)                         # the parameter is shared by every backend's case
            t.ns.mount(rest.pop("at"), **rest)
    assert L.at().ns.mounts() == {}


def test_mounts_and_the_mounted_names(L, tree):
    assert L.at().ns.mounts() == {"cfg": {"root": "cfgs", "repo": "myrepo"}}
    assert "mnt.cfg" in L.at().ns._mounted_names()


def test_repr_names_where_it_resolves(L):
    assert repr(L.at().ns) == f"<LedgerNamespace rev {L.at().id}>"
    with L.transaction(by="t") as t:
        assert repr(t.ns) == "<LedgerNamespace transaction>"
    assert repr(LedgerNamespace(L)) == f"<LedgerNamespace {L!r}>"


def test_a_namespace_with_no_ledger_and_a_config_naming_none_is_refused(tmp_path, monkeypatch):
    from dvc_dat import do
    monkeypatch.setattr(do, "_ledger_of", lambda config: None)
    with pytest.raises(RuntimeError, match="names no active ledger"):
        LedgerNamespace(config=tmp_path / ".datconfig.yaml").rev()


# -- mounted_commands -----------------------------------------------------------------------------------------------


def test_mounted_commands_reads_functions_and_specs_off_the_files(L, tree):
    write(tree, "tools.py", """
        from dvc_dat.just import command
        import dvc_dat.just as just

        @command(args="GAME", help="cut one game")
        def cut(rev, *, game):
            return game

        @just.command(help="list them")
        def listing(rev):
            return []

        @command(args=ARGS, help="not a literal")
        def skipped(rev):
            return 0

        @command(args="", help="")
        def refused(rev):
            return 0

        def plain(rev):
            return 0
    """)
    write(tree, "pkg/__init__.py", """
        from dvc_dat.just import command

        @command(help="from a package")
        def top(rev):
            return 0
    """)
    write(tree, "broken.py", "def (:\n")
    write(tree, "run.yaml", "main: mnt.cfg.tools.cut\ncommand: {args: GAME, help: run it}\n")
    write(tree, "flag.json", '{"main": "mnt.cfg.tools.cut", "command": true}')
    write(tree, "notcmd.yaml", "main: mnt.cfg.tools.cut\n")
    write(tree, "list.yaml", "- 1\n- 2\n")
    write(tree, "bad.yaml", "a: [\n")
    got = {name: (decl, path.name) for name, decl, path in mounted_commands(L.at())}
    assert got == {
        "mnt.cfg.tools.cut": ({"args": "GAME", "help": "cut one game"}, "tools.py"),
        "mnt.cfg.tools.listing": ({"args": "", "help": "list them"}, "tools.py"),
        "mnt.cfg.pkg.top": ({"args": "", "help": "from a package"}, "__init__.py"),
        "mnt.cfg.run": ({"args": "GAME", "help": "run it"}, "run.yaml"),
        "mnt.cfg.flag": ({"args": "", "help": ""}, "flag.json"),
    }
    assert sorted(got) == sorted(name for name, _d, _p in L.at().ns._commands())


def test_mounted_commands_skips_a_mount_with_no_checkout(L, tree):
    write(tree, "run.yaml", "main: x.y\ncommand: true\n")
    with L.transaction(by="t") as t:
        t.ns.mount("mnt.far", root="x", repo="elsewhere")
    assert [name for name, _d, _p in mounted_commands(L.at())] == ["mnt.cfg.run"]
