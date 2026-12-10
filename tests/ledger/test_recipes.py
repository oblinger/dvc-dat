"""The ledger's just verbs (`dvc_dat.ledger.recipes`), called in this process: each verb's output and refusal.

`tests/test_cli.py` runs the same verbs as processes through `just`; here they run on a ledger of the test's own,
so their refusals (a malformed argument, a short kind that names none or several, a verb missing what it needs)
and their pure helpers are checked line by line.
"""

import json

import pytest
from hypothesis import given, strategies as st

from dvc_dat.ledger import Ledger, recipes
from ledger_kinds import Plain, Video

HEX = "0123456789abcdef"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A SQLite ledger every verb opens as `Ledger()`; no checkout is imported."""
    led = Ledger(tmp_path / "ledger", create=True)
    monkeypatch.setattr(recipes, "Ledger", lambda: led)
    monkeypatch.setattr(recipes, "import_checkout", lambda: None)
    monkeypatch.setattr(recipes, "BY", "human:tester")
    return led


def seal(led, v):
    with led.transaction(by="t") as t:
        return v.seal(t)


# -- main: the verb table and the refusal shape ---------------------------------------------------------------


@pytest.mark.parametrize("argv", [[], ["nope"], ["VALUES"]])
def test_main_without_a_known_verb_prints_usage_and_exits_2(argv, capsys):
    assert recipes.main(argv) == 2
    err = capsys.readouterr().err
    assert err.startswith("usage: python -m dvc_dat.ledger.recipes {") and all(v in err for v in recipes.RECIPES)


def test_main_prints_a_refusal_as_its_type_and_message_and_exits_1(world, capsys):
    assert recipes.main(["value", "s=nothing-here"]) == 1
    assert capsys.readouterr().out.startswith("KeyError: ")


def test_main_lets_an_unexpected_error_through(world, monkeypatch):
    def boom(args):
        raise ZeroDivisionError("not a refusal")
    monkeypatch.setitem(recipes.RECIPES, "values", boom)
    with pytest.raises(ZeroDivisionError):
        recipes.main(["values"])


# -- parse: k=v -------------------------------------------------------------------------------------------------


def test_parse_reads_json_else_the_text():
    assert recipes.parse(["n=3", "x=1.5", "ok=true", "none=null", "l=[1,2]", "s=G1", "d=2026-01-01", "e="]) == {
        "n": 3, "x": 1.5, "ok": True, "none": None, "l": [1, 2], "s": "G1", "d": "2026-01-01", "e": ""}


def test_parse_splits_at_the_first_equals():
    assert recipes.parse(["q=a=b"]) == {"q": "a=b"}


@pytest.mark.parametrize("bad", ["bare", "=3"])
def test_parse_refuses_an_argument_that_is_not_k_v(bad):
    with pytest.raises(SystemExit, match="an argument is k=v"):
        recipes.parse([bad])


@given(st.dictionaries(st.text(alphabet=st.characters(blacklist_characters="=", blacklist_categories=("Cs",)),
                               min_size=1),
                       st.one_of(st.integers(), st.booleans(), st.none(),
                                 st.lists(st.integers(), max_size=3))))
def test_parse_round_trips_json_values(kw):
    assert recipes.parse([f"{k}={json.dumps(v)}" for k, v in kw.items()]) == kw


# -- the pure helpers ---------------------------------------------------------------------------------------------


@given(st.text(alphabet=HEX, min_size=64, max_size=64))
def test_short_prints_a_content_hash_as_eight_hex(h):
    assert recipes.short(h) == "#" + h[:8]


@given(st.text(max_size=80))
def test_short_leaves_anything_else_as_is(s):
    if len(s) == 64 and all(c in HEX for c in s):
        return
    assert recipes.short(s) == s


def test_short_wants_lower_case_hex():
    upper = "A" * 64
    assert recipes.short(upper) == upper


@pytest.mark.parametrize("text, shown", [
    (None, "(none)"),
    ("ref:pkg.mod.Video:" + "a" * 64, "Video:aaaaaaaa"),
    ("sha256:" + "b" * 64, "bbbbbbbb"),
    ("db/code/" + "c" * 40, "cccccccc"),
    ("q:kind=Video", "query kind=Video"),
    ('["x", "y", "z"]', "-> 3 value(s)"),
    ("plain", "plain"),
])
def test_brief(text, shown):
    assert recipes.brief(text) == shown


@pytest.mark.parametrize("text, items", [
    ("a,b,c", ["a", "b", "c"]),
    ("1,two,3", [1, "two", 3]),
    ('["a", 2]', ["a", 2]),
    ("a,,b,", ["a", "b"]),
    ("G1", ["G1"]),
])
def test_over_value(text, items):
    assert recipes.over_value(text) == items


# -- set, history, index --------------------------------------------------------------------------------------------


def test_set_writes_facts_and_prints_them(world, capsys):
    recipes.set_recipe(["game/G1", "home=G4", 'meta={"a": 1}'])
    assert capsys.readouterr().out.strip() == "game/G1 home=G4 meta={'a': 1}"
    top = world.at()
    assert top["game/G1", "home"] == "G4" and top["game/G1", "meta"] == {"a": 1}
    assert top[top.tx, "db/by"] == "human:tester"


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="set parses n=3 as the JSON number 3, which a fact refuses (a number is its string)")
def test_set_takes_a_number_as_typed(world):
    recipes.set_recipe(["game/G1", "n=3"])
    assert world.at()["game/G1", "n"] == "3"


def test_set_alias_points_a_name_at_a_value_by_prefix(world, capsys):
    a, b = seal(world, Plain(b"a")), seal(world, Plain(b"b"))
    recipes.set_recipe(["best", f"alias={a[:10]}"])
    assert capsys.readouterr().out.strip() == f"best: (none) -> #{a[:8]}"
    recipes.set_recipe(["best", f"alias={b}"])
    assert capsys.readouterr().out.strip() == f"best: #{a[:8]} -> #{b[:8]}"
    assert world.at()["best", "db/alias"] == b


def test_set_alias_to_a_prefix_nothing_holds_is_a_refusal(world, capsys):
    assert recipes.main(["set", "best", "alias=ffff"]) == 1
    assert capsys.readouterr().out.startswith("KeyError: ")


def test_history_lists_adds_and_removes_of_one_subject(world, capsys):
    recipes.set_recipe(["game/G1", "home=G4"])
    with world.transaction(by="human:tester") as t:
        t.remove("game/G1", "home", "G4")
        t.add("game/G1", "home", "G5")
    recipes.set_recipe(["game/G2", "home=G9"])
    capsys.readouterr()
    recipes.history(["game/G1"])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["rev", "by", "predicate", "object"]
    rows = [line.split() for line in lines[1:]]
    assert ["1", "human:tester", "home", "G4"] in rows and ["2", "human:tester", "-home", "G4"] in rows
    assert ["2", "human:tester", "home", "G5"] in rows and not any("G9" in r for r in rows)


def test_history_prints_a_hash_short_and_a_structured_writer_as_json(world, capsys):
    h = seal(world, Plain(b"x"))
    with world.transaction(by={"user": "ann", "host": "h1"}) as t:
        t.add("best", "db/alias", h)
    recipes.history(["best"])
    row = capsys.readouterr().out.splitlines()[-1].split()
    assert row[1] == '{"host":"h1","user":"ann"}' and row[-1] == f"#{h[:8]}"


def test_index_declares_the_index_and_counts_the_subjects(world, capsys):
    recipes.set_recipe(["game/G1", "home=G4"])
    recipes.set_recipe(["game/G2", "home=G5"])
    capsys.readouterr()
    recipes.index(["home"])
    assert capsys.readouterr().out.strip() == "home: indexed; 2 subjects hold it"
    assert world.at()["db/pred/home", "db/index"] == "true"


# -- values, value, short kinds -------------------------------------------------------------------------------------


def test_values_prints_each_value_with_its_preds(world, capsys):
    with world.transaction(by="t") as t:
        t.add("db/pred/game", "db/cardinality", "many")
        t.add("db/pred/span", "db/type", "json")
    v = Video(b"f")
    v.preds.update(game=["G1", "G2"], camera="wide", span=[0, 9])
    s = seal(world, v)
    recipes.values(["kind=Video"])
    line = capsys.readouterr().out.strip()
    assert line.startswith(f"#{s[:8]}") and "game=G1,G2" in line and "camera=wide" in line and "span=[0, 9]" in line


def test_value_refuses_several(world, capsys):
    seal(world, Plain(b"1"))
    seal(world, Plain(b"2"))
    assert recipes.main(["value", "kind=ledger_kinds.Plain"]) == 1
    assert capsys.readouterr().out.startswith("Multiple: ")


def test_short_kind_takes_a_dotted_name_as_is(world):
    assert recipes.short_kind(world.at(), "a.b.Video") == "a.b.Video"


def test_short_kind_resolves_the_one_kind_with_that_last_part(world):
    seal(world, Plain(b"1"))
    assert recipes.short_kind(world.at(), "Plain") == "ledger_kinds.Plain"


def test_short_kind_refuses_none_and_several(world):
    with pytest.raises(SystemExit, match="kind 'Plain': no db/kind rows match"):
        recipes.short_kind(world.at(), "Plain")
    seal(world, Plain(b"1"))
    with world.transaction(by="t") as t:
        t.add("other", "db/kind", "elsewhere.Plain")
    with pytest.raises(SystemExit, match="kind 'Plain': 2 db/kind rows match"):
        recipes.short_kind(world.at(), "Plain")


# -- bump ------------------------------------------------------------------------------------------------------


def test_bump_a_ledger_clock_patch_asks_nothing(world, capsys):
    recipes.bump_recipe(["db"])
    assert capsys.readouterr().out.strip() == "db: 0.0.0 -> 0.0.1, a release"
    recipes.bump_recipe(["stage/x"])
    assert capsys.readouterr().out.strip() == "stage/x: 0.0.0 -> 0.0.1"
    assert world.at("0.0.1").id == 1 and world.at().get("stage/x", "db/version") == "0.0.1"


def test_bump_refuses_a_code_clock(world, capsys):
    assert recipes.main(["bump", "db/repo/x"]) == 1
    assert capsys.readouterr().out.startswith("TypeError: db/repo/x: a code version lives in its source")
    assert world.at().id == 0


def test_bump_minor_asks_and_takes_only_yes(world, capsys, monkeypatch):
    import io
    recipes.bump_recipe(["db"])
    monkeypatch.setattr("sys.stdin", io.StringIO("yes\n"))
    recipes.bump_recipe(["db", "minor"])
    out = capsys.readouterr().out
    assert "db: 0.0.1 -> 0.1.0? yes" in out and out.strip().endswith("db: 0.0.1 -> 0.1.0, a release")
    monkeypatch.setattr("sys.stdin", io.StringIO("y\n"))
    assert recipes.main(["bump", "db", "major"]) == 1
    assert world.at().get("db", "db/version") == "0.1.0"


# -- pin, reduce, why: their argument refusals ---------------------------------------------------------------------


def test_pin_refuses_an_unknown_keyword(world):
    with pytest.raises(SystemExit, match="pin takes recursive= and rerun=, not force, x"):
        recipes.pin_recipe(["v", "force=true", "x=1"])


def test_reduce_needs_a_name_and_its_inputs(world):
    with pytest.raises(SystemExit, match=r"reduce NAME over="):
        recipes.reduce_recipe([])
    with pytest.raises(SystemExit, match="over=A,B,C names the inputs"):
        recipes.reduce_recipe(["mnt.x.f", "k=1"])


def test_why_of_a_name_nothing_holds_is_a_refusal(world, capsys):
    assert recipes.main(["why", "nothing"]) == 1
    assert capsys.readouterr().out.split(":")[0] in {"KeyError", "LookupError", "ValueError"}


def test_reduced_from_is_none_for_a_value_no_reduce_made(world):
    s = seal(world, Plain(b"1"))
    assert recipes.reduced_from(world.at(), s) is None


# -- the writer: `human:$USER`, else a placeholder naming no one ---------------------------------------------------


@pytest.mark.parametrize("user, by", [("ann", "human:ann"), (None, "human:unknown"), ("", "human:unknown")])
def test_the_verbs_write_as_the_user_else_as_unknown(user, by, monkeypatch):
    import importlib

    from dvc_dat.ledger.rev import default_by

    if user is None:
        monkeypatch.delenv("USER", raising=False)
    else:
        monkeypatch.setenv("USER", user)
    assert default_by() == by
    try:
        assert importlib.reload(recipes).BY == by
    finally:
        monkeypatch.undo()
        importlib.reload(recipes)
