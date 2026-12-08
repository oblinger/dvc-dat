"""An unsealed dat's preds, held to `Dat.preds`'s docstring: read afresh from the folder on each access (the spec's
scalar `dat.kwargs`, then `_result_.yaml`'s scalar top-level entries other than `dat:`, then `dat.preds`, a later
source winning), under every pred written by hand, which wins; a pred deleted by hand stays deleted.

A hypothesis property drives every dict method on `dat.preds` against a model of that rule while the folder's own
files change underneath, and `_read_folder`'s refusals are checked beside it.
"""

import json

import pytest
import yaml
from hypothesis import HealthCheck, given, settings, strategies as st

from dvc_dat import Dat
from dvc_dat.core import _read_folder


def folder(tmp_path, spec=None, result=None, name="d"):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    if spec is not None:
        (d / "_spec_.yaml").write_text(yaml.safe_dump(spec))
    if result is not None:
        (d / "_result_.yaml").write_text(yaml.safe_dump(result))
    return d


def test_preds_merge_kwargs_then_results_then_dat_preds(tmp_path):
    d = folder(tmp_path, {"dat": {"kwargs": {"a": 1, "b": "k", "c": "k", "nested": {"x": 1}, "l": [1]},
                                  "preds": {"c": "p", "flag": True}}},
               {"b": "r", "c": "r", "score": 0.5, "dat": {"sha256": "x"}, "db/x": "no", "deep": {"y": 2}})
    assert dict(Dat(d).preds) == {"a": 1, "b": "r", "c": "p", "flag": True, "score": 0.5}


def test_preds_are_read_afresh_but_a_hand_write_wins(tmp_path):
    d = folder(tmp_path, {"dat": {"kwargs": {"a": 1}}})
    dat = Dat(d)
    dat.preds["a"] = 5
    (d / "_result_.yaml").write_text(yaml.safe_dump({"a": 2, "b": 3}))
    assert dict(dat.preds) == {"a": 5, "b": 3}
    del dat.preds["b"]
    (d / "_result_.yaml").write_text(yaml.safe_dump({"a": 2, "b": 4, "c": 6}))
    assert dict(dat.preds) == {"a": 5, "c": 6}


def test_setting_preds_whole_makes_every_key_a_hand_write(tmp_path):
    d = folder(tmp_path, {"dat": {"kwargs": {"a": 1, "b": 2}}})
    dat = Dat(d)
    dat.preds = {"a": 9}
    assert dict(dat.preds) == {"a": 9, "b": 2}


def test_a_folder_with_no_spec_has_no_preds(tmp_path):
    d = folder(tmp_path)
    assert dict(Dat(d).preds) == {} and _read_folder(str(d)) == ({}, {})


def test_a_json_spec_is_read_when_there_is_no_yaml(tmp_path):
    d = folder(tmp_path)
    (d / "_spec_.json").write_text(json.dumps({"dat": {"kwargs": {"a": 1}}}))
    assert _read_folder(str(d))[0] == {"dat": {"kwargs": {"a": 1}}} and dict(Dat(d).preds) == {"a": 1}


@pytest.mark.parametrize("text", ["- 1\n- 2\n", "just text\n", "3\n"])
def test_a_spec_that_is_not_a_mapping_is_refused(tmp_path, text):
    d = folder(tmp_path)
    (d / "_spec_.yaml").write_text(text)
    with pytest.raises(TypeError, match="a spec is a mapping"):
        _read_folder(str(d))


@pytest.mark.parametrize("text", ["- 1\n", "text\n", ""])
def test_a_result_that_is_not_a_mapping_reads_as_empty(tmp_path, text):
    d = folder(tmp_path, {"dat": {"kwargs": {"a": 1}}})
    (d / "_result_.yaml").write_text(text)
    assert _read_folder(str(d))[1] == {} and dict(Dat(d).preds) == {"a": 1}


def test_pop_popitem_setdefault_and_clear(tmp_path):
    d = folder(tmp_path, {"dat": {"kwargs": {"a": 1, "b": 2}}})
    dat = Dat(d)
    p = dat.preds
    assert p.setdefault("a", 7) == 1 and p.setdefault("z", 7) == 7
    assert p.pop("a") == 1 and p.pop("missing", "dflt") == "dflt"
    with pytest.raises(KeyError):
        p.pop("missing")
    assert dict(dat.preds) == {"b": 2, "z": 7}
    k, v = dat.preds.popitem()
    assert (k, v) in {("b", 2), ("z", 7)} and k not in dat.preds
    dat.preds |= {"y": 1}
    dat.preds.update({"x": 2}, w=3)
    dat.preds.clear()
    assert dict(dat.preds) == {}
    (d / "_result_.yaml").write_text(yaml.safe_dump({"fresh": 1}))
    assert dict(dat.preds) == {"fresh": 1}, "a key cleared by hand stays gone; a new folder key still shows"


KEYS = st.sampled_from(["a", "b", "c", "d"])
VALS = st.one_of(st.integers(-3, 3), st.sampled_from(["x", "y"]), st.booleans())
OPS = st.one_of(
    st.tuples(st.just("set"), KEYS, VALS),
    st.tuples(st.just("del"), KEYS),
    st.tuples(st.just("update"), st.dictionaries(KEYS, VALS, max_size=3)),
    st.tuples(st.just("ior"), st.dictionaries(KEYS, VALS, max_size=3)),
    st.tuples(st.just("setdefault"), KEYS, VALS),
    st.tuples(st.just("pop"), KEYS),
    st.tuples(st.just("popitem")),
    st.tuples(st.just("clear")),
    st.tuples(st.just("files"), st.dictionaries(KEYS, VALS, max_size=3), st.dictionaries(KEYS, VALS, max_size=3)),
)


@settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(ops=st.lists(OPS, max_size=12))
def test_preds_follow_the_hand_writes_over_the_folder_rule(tmp_path_factory, ops):
    root = tmp_path_factory.mktemp("preds")
    kwargs, result = {"a": 1, "b": 2}, {}
    d = folder(root, {"dat": {"kwargs": kwargs}}, result)
    dat = Dat(d)
    explicit, dropped = {}, set()

    def model():
        defaults = {**kwargs, **result}
        return {**{k: v for k, v in defaults.items() if k not in explicit and k not in dropped}, **explicit}

    for op in ops:
        now = model()
        kind = op[0]
        if kind == "set":
            dat.preds[op[1]] = op[2]
            explicit[op[1]] = op[2]
            dropped.discard(op[1])
        elif kind == "del":
            if op[1] not in now:
                with pytest.raises(KeyError):
                    del dat.preds[op[1]]
                continue
            del dat.preds[op[1]]
            explicit.pop(op[1], None)
            dropped.add(op[1])
        elif kind in ("update", "ior"):
            if kind == "update":
                dat.preds.update(op[1])
            else:
                p = dat.preds
                p |= op[1]
            for k, v in op[1].items():
                explicit[k] = v
                dropped.discard(k)
        elif kind == "setdefault":
            got = dat.preds.setdefault(op[1], op[2])
            if op[1] in now:
                assert got == now[op[1]]
            else:
                assert got == op[2]
                explicit[op[1]] = op[2]
                dropped.discard(op[1])
        elif kind == "pop":
            if op[1] not in now:
                assert dat.preds.pop(op[1], None) is None
                continue
            assert dat.preds.pop(op[1]) == now[op[1]]
            explicit.pop(op[1], None)
            dropped.add(op[1])
        elif kind == "popitem":
            if not now:
                with pytest.raises(StopIteration):
                    dat.preds.popitem()
                continue
            k, v = dat.preds.popitem()
            assert now[k] == v
            explicit.pop(k, None)
            dropped.add(k)
        elif kind == "clear":
            dat.preds.clear()
            dropped.update(now)
            explicit.clear()
        else:
            kwargs, result = op[1], op[2]
            folder(root, {"dat": {"kwargs": kwargs}}, result)
        assert dict(dat.preds) == model()
