"""`pin`'s refusals and its pure parts, held to the module docstring: what is not a sealed run's result is
`NotPinned` (or `TypeError` for what names no value at all) before any tag or row; a rerun's outcome reads the
bits first, then the claim's level; a rerun's interpreter is the worktree's locked one or this one.

The pin and rerun round trips over real git checkouts are in `test_run_rev.py` and `test_leg8.py`.
"""

import sys

import pytest

from dvc_dat.ledger import NotPinned, Ref
from dvc_dat.ledger import pin as pin_mod
from dvc_dat.ledger.claim import EXACT
from ledger_kinds import Plain


def seal(L, v, **kw):
    with L.transaction(by="t") as t:
        return v.seal(t, **kw)


def test_an_unsaved_value_is_not_pinned(L):
    with pytest.raises(NotPinned, match="an unsaved Plain: save it first"):
        pin_mod.subject_of(L.at(), Plain(b"x"))


def test_a_name_that_holds_nothing_is_not_pinned(L):
    with pytest.raises(NotPinned, match="'nothing' holds no value at rev 0"):
        pin_mod.subject_of(L.at(), "nothing")
    with pytest.raises(NotPinned, match="holds no value"):          # a Ref to it: refused by run_of
        L.at().pin(Ref(L.at(), "nothing"))


@pytest.mark.parametrize("bad", ["", 3, None, b"name"])
def test_what_names_no_value_at_all_is_a_type_error(L, bad):
    with pytest.raises(TypeError, match="pin takes a sealed Value, a Ref or a name"):
        pin_mod.subject_of(L.at(), bad)


def test_a_sealed_value_a_ref_and_its_alias_name_one_subject(L):
    v = Plain(b"x")
    s = seal(L, v, name="best")
    rev = L.at()
    assert pin_mod.subject_of(rev, v) == pin_mod.subject_of(rev, Ref(rev, s)) == pin_mod.subject_of(rev, "best") == s


def test_a_value_no_run_made_is_not_pinned(L):
    s = seal(L, Plain(b"x"))
    with pytest.raises(NotPinned, match=r"is not a run's result \(provenance seal\)"):
        pin_mod.run_of(L.at(), s)


def test_a_subject_with_no_value_is_not_pinned_by_run_of(L):
    with L.transaction(by="t") as t:
        t.add("game/G1", "home", "G4")
    with pytest.raises(NotPinned, match="holds no value"):
        pin_mod.run_of(L.at(), "game/G1")


def test_pin_and_rerun_of_a_plain_seal_write_nothing(L):
    s = seal(L, Plain(b"x"))
    top = L.at().id
    with pytest.raises(NotPinned):
        L.at().pin(s)
    with pytest.raises(NotPinned):
        L.at().rerun(s)
    assert L.at().id == top and L.at().get(s, "db/rerunnable") is None


@pytest.mark.parametrize("same, level, outcome", [
    (True, EXACT, pin_mod.REPRODUCED),
    (True, None, pin_mod.REPRODUCED),
    (False, EXACT, pin_mod.DIFFERED_DETERMINISTIC),
    (False, True, pin_mod.DIFFERED_AS_ALLOWED),
    (False, None, pin_mod.DIFFERED_NONDETERMINISTIC),
    (False, False, pin_mod.DIFFERED_NONDETERMINISTIC),
])
def test_outcome_reads_the_bits_then_the_level(same, level, outcome):
    assert pin_mod.outcome_of(same, level) == outcome


def test_reruns_check_out_beside_the_art_store(L):
    assert pin_mod.worktree_root(L) == L._store.art.root.parent / "rerun"


def test_a_worktree_without_a_lock_reruns_in_this_interpreter(tmp_path):
    assert pin_mod.interpreter_for(tmp_path) == sys.executable


def test_a_locked_worktree_without_uv_is_not_pinned(tmp_path, monkeypatch):
    (tmp_path / "uv.lock").write_text("")
    monkeypatch.setattr(pin_mod.shutil, "which", lambda name: None)
    with pytest.raises(NotPinned, match="uv is not on PATH"):
        pin_mod.interpreter_for(tmp_path)
