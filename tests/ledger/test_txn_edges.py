"""A transaction and a revision at their edges, held to their docstrings: `attr`'s dotted walk, `by=`, a hand
seal's provenance, `db/tag` names, the bracket write and delete (with a hypothesis round trip of `t[s] = record`),
the transaction's life (entered once, `rev` only once committed, an exception writes nothing, a locked body past its
limit writes nothing), and a revision's bracket read and `at`'s refusals.
"""

import time
from types import SimpleNamespace

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from dvc_dat.ledger import Ledger, LockTimeout, Unlocked, attr
from dvc_dat.ledger.txn import _semver, _tag_name, by_text, check_provenance


# -- attr: a dotted walk ---------------------------------------------------------------------------------------------


def test_attr_walks_mappings_sequences_and_attributes():
    obj = {"a": [10, {"b": SimpleNamespace(c=("x", "y"))}]}
    assert attr(obj, "a.0") == 10
    assert attr(obj, "a.1.b.c.1") == "y"
    assert attr(obj, "a.-1.b.c.-2") == "x"


@pytest.mark.parametrize("path", ["missing", "a.5", "a.1.b.d", "a.0.real.nope", "a.x"])
def test_attr_names_the_first_missing_step(path):
    obj = {"a": [10, {"b": SimpleNamespace(c=1)}]}
    with pytest.raises(KeyError, match=repr(path)):
        attr(obj, path)


@pytest.mark.parametrize("path", ["", None, 3])
def test_attr_refuses_an_empty_or_non_str_path(path):
    with pytest.raises(TypeError, match="a path is a non-empty dotted str"):
        attr({}, path)


@given(st.recursive(st.integers(), lambda inner: st.one_of(
    st.lists(inner, min_size=1, max_size=3),
    st.dictionaries(st.text(alphabet="abc", min_size=1, max_size=2), inner, min_size=1, max_size=3)), max_leaves=8))
def test_attr_reaches_every_leaf_by_its_path(tree):
    def leaves(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                yield from leaves(v, path + [k])
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from leaves(v, path + [str(i)])
        else:
            yield path, node
    for path, leaf in leaves(tree, []):
        if path:
            assert attr(tree, ".".join(path)) == leaf


# -- the writer, provenance, versions, tags --------------------------------------------------------------------------


def test_by_text_tags_a_str_and_a_canonical_json_dict():
    assert by_text("human:ann") == "str:human:ann"
    assert by_text({"user": "ann", "host": "h"}) == by_text({"host": "h", "user": "ann"})
    assert by_text({"user": "ann"}).startswith("json:")


@pytest.mark.parametrize("by", ["", {}, None, 3, ["ann"], {1: "a"}, {"t": (1, 2)}, {"x": object()}])
def test_by_text_refuses_anything_else(by):
    with pytest.raises(TypeError, match="by is"):
        by_text(by)


def test_a_transaction_refuses_a_bad_by_before_writing(L):
    with pytest.raises(TypeError):
        with L.transaction(by="") as t:
            t.add("g", "home", "a")
    assert L.at().id == 0


def test_check_provenance():
    assert check_provenance(None) == "seal" and check_provenance("import") == "import"
    with pytest.raises(TypeError, match="provenance is a str"):
        check_provenance("")
    with pytest.raises(ValueError, match="eval: provenance is written by eval alone"):
        check_provenance("eval:mine")


@pytest.mark.parametrize("text, key", [("1.2.3", (1, 2, 3, 1, 0)), ("1.2.3.dev4", (1, 2, 3, 0, 4)),
                                       ("1.2", None), ("v1.2.3", None), ("1.2.3-rc1", None), (None, None)])
def test_semver(text, key):
    assert _semver(text) == key


def test_semver_orders_dev_releases_before_their_release():
    order = ["1.3.5", "1.3.6.dev1", "1.3.6.dev2", "1.3.6", "1.4.0.dev0", "1.4.0"]
    assert sorted(order, key=_semver) == order


@pytest.mark.parametrize("subject, name", [("g", "ok"), ("db", ""), ("db", " "), ("db", "12"), ("db", "1.2.3"),
                                           ("db", "2026-11-02"), ("db", "2026-11-02T14"), ("db", 3)])
def test_a_tag_that_could_be_read_as_something_else_is_refused(subject, name):
    with pytest.raises(ValueError):
        _tag_name(subject, name)


def test_a_tag_names_its_revision(L):
    with L.transaction(by="t") as t:
        t.add("g", "home", "a")
    with L.transaction(by="t") as t:
        t.add("db", "db/tag", "2026-Q4-official")
        t.add("g", "home", "b")
    assert L.at("2026-Q4-official").id == 2
    with pytest.raises(ValueError):
        with L.transaction(by="t") as t:
            t.add("db", "db/tag", "1.0.0")
    assert L.at().id == 2


# -- the transaction's life -----------------------------------------------------------------------------------------


def test_a_transaction_is_entered_once_and_has_a_rev_only_once_committed(L):
    t = L.transaction(by="t")
    with pytest.raises(RuntimeError, match="has no rev"):
        t.rev
    with t:
        t.add("g", "home", "a")
        with pytest.raises(RuntimeError, match="has no rev"):
            t.rev
    assert t.rev.id == 1
    with pytest.raises(RuntimeError, match="entered once"):
        with t:
            pass


def test_an_exception_in_the_body_writes_nothing(L):
    with pytest.raises(ZeroDivisionError):
        with L.transaction(by="t") as t:
            t.add("g", "home", "a")
            1 / 0
    assert L.at().id == 0
    with pytest.raises(RuntimeError, match="has no rev"):
        t.rev


def test_writes_after_the_with_block_are_refused(L):
    with L.transaction(by="t") as t:
        t.add("g", "home", "a")
    with pytest.raises(Exception):
        t.add("g", "home", "b")
    assert L.at()["g", "home"] == "a"


def test_a_locked_body_past_its_limit_writes_nothing(L):
    with pytest.raises(LockTimeout, match="ran past its limit"):
        with L.transaction(by="t", lock=0.2) as t:
            t.add("g", "home", "a")
            time.sleep(0.4)
    assert L.at().id == 0
    with L.transaction(by="t", lock=5) as t:                    # the lock was released
        t.add("g", "home", "b")
    assert L.at()["g", "home"] == "b"


def test_the_previous_rev_needs_a_lock(L):
    with pytest.raises(Unlocked):
        with L.transaction(by="t") as t:
            t.previous_rev
    with L.transaction(by="t", lock=5) as t:
        assert t.previous_rev.id == 0


# -- the bracket write and delete --------------------------------------------------------------------------------------


@pytest.mark.parametrize("key, value, match", [
    (("g", "home", "x"), "a", "a bracket write is t"),
    (("g", "db/doc"), "a", "machinery is not written through the bracket"),
    ("g", ["home", "a"], "takes a dict"),
    ("g", {"": "a"}, "a record key is a non-empty str"),
    ("g", {3: "a"}, "a record key is a non-empty str"),
])
def test_a_malformed_bracket_write_is_refused_and_writes_nothing(L, key, value, match):
    with L.transaction(by="t", lock=5) as t:
        t["g"] = {"home": "kept"}
    with pytest.raises(TypeError, match=match):
        with L.transaction(by="t", lock=5) as t:
            t[key] = value
    assert L.at()["g"] == {"home": "kept"} and L.at().id == 1


def test_a_record_write_needs_a_lock(L):
    with pytest.raises(Unlocked):
        with L.transaction(by="t") as t:
            t["g"] = {"home": "a"}


def test_a_db_key_equal_to_the_current_row_is_allowed_in_a_record(L):
    with L.transaction(by="t") as t:
        t.add("g", "db/doc", "about g")
        t.add("g", "home", "a")
    with L.transaction(by="t", lock=5) as t:
        t["g"] = {"db/doc": "about g", "home": "b"}
    assert L.at()["g"] == {"db/doc": "about g", "home": "b"}


@pytest.mark.parametrize("key, match", [(("g", "home", "x"), "del takes"), (("g", "db/doc"), "machinery is not retracted")])
def test_a_malformed_bracket_delete_is_refused(L, key, match):
    with pytest.raises(TypeError, match=match):
        with L.transaction(by="t", lock=5) as t:
            del t[key]


def test_del_retracts_one_predicate_or_every_user_row(L):
    with L.transaction(by="t") as t:
        t.add("db/pred/team", "db/cardinality", "many")
        t.add("g", "db/doc", "about g")
        t.add("g", "home", "a")
        t.add("g", "away", "b")
        t.add("g", "team", "x")
        t.add("g", "team", "y")
    with L.transaction(by="t", lock=5) as t:
        del t["g", "team"]
    assert L.at().all("g", "team") == [] and L.at()["g", "home"] == "a"
    with L.transaction(by="t", lock=5) as t:
        del t["g"]
    assert L.at()["g"] == {"db/doc": "about g"}


def test_del_of_nothing_held_writes_only_the_transaction(L):
    with L.transaction(by="t", lock=5) as t:
        del t["nobody"]
        del t["nobody", "home"]
    assert [r for r in L.at().history() if r.subject in ("nobody",)] == []


KEY = st.text(alphabet="abcdefgh", min_size=1, max_size=4)
OBJ = st.one_of(st.text(min_size=1, max_size=5).filter(lambda s: not s.startswith(("eval:",))),
                st.dictionaries(KEY, st.integers(), min_size=1, max_size=2))


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(records=st.lists(st.dictionaries(KEY, OBJ, max_size=4), min_size=1, max_size=4))
def test_a_record_write_leaves_the_subject_equal_to_the_record(tmp_path_factory, records):
    L = Ledger(tmp_path_factory.mktemp("rec") / "l", create=True)
    for rec in records:
        with L.transaction(by="t", lock=5) as t:
            t["g"] = rec
        got = {p: L.at()["g", p] for p in rec}
        assert got == rec
        assert set(L.at()._record_of("g")) == set(rec)
    L.close()


# -- a revision's bracket read and at ---------------------------------------------------------------------------------


def test_a_revision_bracket_read_and_its_refusals(L):
    with L.transaction(by="t") as t:
        t.add("db/pred/team", "db/cardinality", "many")
        t.add("g", "home", "a")
        t.add("g", "team", "x")
    rev = L.at()
    assert rev["g"] == {"home": "a", "team": ["x"]} and rev["g", "home"] == "a" and rev["g", "home", "a"].id == 1
    for key, error in ((("nobody",), KeyError), (("g", "away"), KeyError), (("g", "home", "b"), KeyError),
                       (("g", "team"), TypeError), ((3,), TypeError), (("g", ""), TypeError)):
        with pytest.raises(error):
            rev[key if len(key) > 1 else key[0]]
    with pytest.raises(TypeError, match="a bracket read is a str"):
        rev[["g"]]
    assert rev.get("g", "away", default="none") == "none"


@pytest.mark.parametrize("which, error", [(True, TypeError), (5, KeyError), (-1, KeyError), ("9", KeyError),
                                          ("9.9.9", KeyError), ("no-such-tag", TypeError), ("", TypeError),
                                          (1.5, TypeError), ("2026-13-02", ValueError), ("1999-01-01", KeyError)])
def test_at_refuses_what_names_no_revision(L, which, error):
    with L.transaction(by="t") as t:
        t.add("g", "home", "a")
    with pytest.raises(error):
        L.at(which)


def test_at_reads_a_digit_string_as_a_revision(L):
    with L.transaction(by="t") as t:
        t.add("g", "home", "a")
    assert L.at("1").id == L.at(1).id == 1 and L.at("0").id == 0
