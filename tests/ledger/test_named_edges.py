"""`ledgers` and `L` with no project, and the guards' registration, held to `named`'s docstrings: with no
`.datconfig.yaml` above the working directory, `ledgers` is empty in every dunder that cannot raise and names the
missing config in every one that may; `L`'s repr says it is unresolved. A guard is a module-level function its
module's import finds, or `TypeError`; `None` removes it; the read guard runs before every named open.
"""

import pytest

from dvc_dat import L, ledgers
from dvc_dat.ledger import Ledger, LedgerError, register_dat_guard, register_read_guard, register_row_guard
from dvc_dat.ledger import named


@pytest.fixture
def nowhere(tmp_path, monkeypatch):
    """A working directory with no config above it."""
    monkeypatch.delenv("DAT_LEDGER", raising=False)
    monkeypatch.delenv("DAT_FOLDERS", raising=False)
    monkeypatch.chdir(tmp_path)
    if named._walk_up(tmp_path)[0] is not None:
        pytest.skip("a .datconfig.yaml above the temp folder")
    return tmp_path


@pytest.fixture
def no_guards():
    yield
    register_read_guard(None)
    register_row_guard(None)
    register_dat_guard(None)


def test_ledgers_with_no_config(nowhere):
    assert dir(ledgers) == []
    assert repr(ledgers).startswith("ledgers (none: no ledgers: no .datconfig.yaml in ")
    assert 3 not in ledgers and None not in ledgers
    for op in (lambda: len(ledgers), lambda: list(ledgers), lambda: "root" in ledgers, lambda: ledgers["root"],
               lambda: ledgers.root):
        with pytest.raises(LedgerError, match="no .datconfig.yaml"):
            op()


def test_l_with_no_config_says_it_is_unresolved(nowhere):
    assert repr(L).startswith("L (unresolved: ")
    with pytest.raises(LedgerError):
        L.at()


def test_shipped_section_with_no_config_is_none(nowhere):
    assert named.shipped_section() is None


def test_ledgers_in_a_project(tmp_path, monkeypatch):
    monkeypatch.delenv("DAT_LEDGER", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".datconfig.yaml").write_text("root: led/root\ndefault: root\n")
    root = Ledger(tmp_path / "led" / "root", create=True)
    Ledger(tmp_path / "led" / "games", create=True)
    with root.transaction(by="t") as t:
        t.add("ledger/games", "ledger/location", "led/games")
    assert repr(ledgers) == f"ledgers({(tmp_path / '.datconfig.yaml').resolve()}: root, games)"
    assert repr(L) == f"L = {ledgers.root!r}"
    with L as led:
        assert led is ledgers.root
    section = named.shipped_section()
    assert section["entries"]["games"].endswith("games") and section["removed"] == []


def test_a_read_guard_must_be_an_importable_module_level_function(no_guards):
    with pytest.raises(TypeError, match="a read guard is a function of a ledger's name"):
        register_read_guard("not callable")
    with pytest.raises(TypeError, match="crosses to a sandbox worker by its import path"):
        register_read_guard(lambda name: None)

    def local(name):
        return None
    with pytest.raises(TypeError, match="crosses to a sandbox worker by its import path"):
        register_read_guard(local)
    for register in (register_row_guard, register_dat_guard):
        with pytest.raises(TypeError):
            register(lambda *a: None)
        with pytest.raises(TypeError, match="is a function"):
            register(3)


def refuse_games(name):
    if name == "games":
        raise PermissionError(f"{name}: refused by the test's guard")


def test_the_read_guard_runs_before_a_named_open_and_none_removes_it(tmp_path, monkeypatch, no_guards):
    monkeypatch.delenv("DAT_LEDGER", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".datconfig.yaml").write_text("root: led/root\n")
    root = Ledger(tmp_path / "led" / "root", create=True)
    Ledger(tmp_path / "led" / "games", create=True)
    with root.transaction(by="t") as t:
        t.add("ledger/games", "ledger/location", "led/games")
    register_read_guard(refuse_games)
    assert named.shipped_read_guard() == f"{__name__}:refuse_games"
    with pytest.raises(PermissionError, match="refused by the test's guard"):
        ledgers["games"]
    register_read_guard(None)
    assert named.shipped_read_guard() is None
    assert isinstance(ledgers["games"], Ledger)


def test_an_adopted_read_guard_is_imported_at_its_first_use(no_guards):
    named.adopt_read_guard(f"{__name__}:refuse_games")
    with pytest.raises(PermissionError):
        named.check_read("games")
    named.check_read("other")
    named.adopt_read_guard(None)
    named.check_read("games")


def test_body_guards_ship_by_path_and_are_silent_outside_a_body(no_guards):
    register_row_guard(None)
    assert named.shipped_body_guards() == {"row": None, "dat": None}
    named.adopt_body_guards({"row": f"{__name__}:refuse_games"})
    assert named.shipped_body_guards() == {"row": f"{__name__}:refuse_games", "dat": None}
    assert named.check_row(None, "s", "p") is None             # no run's body is running here
    named.check_dat("/anywhere")
    named.adopt_body_guards(None)
    assert named.shipped_body_guards() == {"row": None, "dat": None}
