"""Bugs from a cold read of the library: each test fails on the code before its fix."""
from pathlib import Path

import pytest

from dvc_dat import Dat


@pytest.fixture
def world(tmp_path):
    from dvc_dat import DatManager, Namespace

    saved = Dat.manager
    data = tmp_path / "data"
    data.mkdir()
    m = DatManager(dat_folders=[str(data)], art_folder=str(tmp_path / "art"), ns=Namespace())
    Dat.manager = m
    yield m
    Dat.manager = saved


def _stored(tmp_path):
    """An art store holding a two-file dat; ``(store, files)``."""
    from dvc_dat.ledger.store import ArtStore, file_sha

    store = ArtStore(tmp_path / "art")
    src = tmp_path / "src"
    src.mkdir()
    (src / "_spec_.yaml").write_text("dat: {kind: dvc_dat.core.Dat}\n")
    (src / "out.txt").write_text("sealed bytes\n")
    files = {}
    for f in src.iterdir():
        h = file_sha(f)
        store.put_path(f, h)
        files[f.name] = h
    return store, files


# --- 1: an absolute name never replaces a folder the store did not place --------------------------
def test_materialise_at_an_absolute_path_keeps_a_users_folder(tmp_path):
    store, files = _stored(tmp_path)
    mine = tmp_path / "my_project"
    (mine / "notes").mkdir(parents=True)
    (mine / "notes" / "thesis.txt").write_text("months of work\n")
    with pytest.raises(FileExistsError):
        Dat._materialise("ab" * 32, files, store, str(mine))
    assert (mine / "notes" / "thesis.txt").read_text() == "months of work\n"


def test_materialise_at_an_absolute_path_keeps_an_edit_and_fills_an_empty_folder(tmp_path):
    store, files = _stored(tmp_path)
    dest = tmp_path / "alias"
    Dat._materialise("ab" * 32, files, store, str(dest))
    (dest / "out.txt").write_text("edited\n")               # bytes the store does not hold: never deleted
    with pytest.raises(FileExistsError):
        Dat._materialise("ab" * 32, files, store, str(dest))
    assert (dest / "out.txt").read_text() == "edited\n"
    empty = tmp_path / "empty"
    empty.mkdir()
    assert sorted(p.name for p in Dat._materialise("ab" * 32, files, store, str(empty)).iterdir()) == \
        ["_spec_.yaml", "out.txt"]


# --- 2: create claims its folder; a creator that loses the race never shares it ------------------
def _race(monkeypatch, path):
    """`os.path.exists(path)` reads False once: another creator makes the folder right after the test."""
    import os
    real, fooled = os.path.exists, []

    def exists(p):
        if os.fspath(p) == str(path) and not fooled:
            fooled.append(p)
            return False
        return real(p)
    monkeypatch.setattr(os.path, "exists", exists)


def test_create_that_loses_the_race_is_refused(world, monkeypatch, tmp_path):
    world.create({"dat": {"name": "r"}, "v": 1})
    _race(monkeypatch, tmp_path / "data" / "r")
    with pytest.raises(FileExistsError):
        world.create({"dat": {"name": "r"}, "v": 2})
    assert "v: 1" in (tmp_path / "data" / "r" / "_spec_.yaml").read_text()


def test_increment_that_loses_the_race_counts_on(world, monkeypatch, tmp_path):
    first = world.create({"dat": {"name": "r", "target_exists": "increment"}, "v": 1})
    _race(monkeypatch, first.get_path())
    second = world.create({"dat": {"name": "r", "target_exists": "increment"}, "v": 2})
    assert second.get_path() != first.get_path()
    assert "v: 1" in Path(first.get_path(), "_spec_.yaml").read_text()


def test_failed_create_leaves_no_claimed_folder(world, tmp_path):
    with pytest.raises(TypeError):
        world.create({"dat": {"name": "bad"}, "v": object()})
    assert not (tmp_path / "data" / "bad").exists()
    (tmp_path / "data" / "runs").mkdir()
    with pytest.raises(TypeError):
        world.create({"dat": {"name": "runs/a/b"}, "v": object()})
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == ["runs"]     # the parents it made go too
    assert list((tmp_path / "data" / "runs").iterdir()) == []


def test_create_at_a_dangling_symlink_is_refused(world, tmp_path):
    import os
    import signal

    os.symlink(str(tmp_path / "unmounted" / "r"), str(tmp_path / "data" / "r"))

    def stuck(*_a):
        raise TimeoutError("create is looping")
    old = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(5)
    try:
        with pytest.raises(FileExistsError):
            world.create({"dat": {"name": "r"}, "v": 1})
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


# --- 5: overwrite never deletes an artifact -----------------------------------------------------
@pytest.mark.parametrize("data_folder_made", [True, False])
def test_overwrite_never_deletes_an_artifact(world, tmp_path, data_folder_made):
    import shutil

    src = tmp_path / "best.bin"
    src.write_bytes(b"the best weights")
    urn = world.save_artifact(src, name="models/best")
    if not data_folder_made:
        shutil.rmtree(tmp_path / "data")
    for name in ("../art/models/best", "../art/models", str(tmp_path / "art" / "models" / "best")):
        with pytest.raises(ValueError, match="artifact"):
            world.create({"dat": {"name": name, "target_exists": "overwrite"}})
    assert sorted(p.name for p in (tmp_path / "art" / "models" / "best").iterdir()) == ["_art_.yaml", "best.bin"]
    assert Path(world.load(urn)).read_bytes() == b"the best weights"


# --- 14, 15: to_excel trims columns, keeps summary labels, never runs a shell ---------------------
def _written(monkeypatch):
    """Every `(frame, index)` `DataFrame.to_excel` is handed (nothing is written to the sheet)."""
    import pandas as pd
    got = []
    monkeypatch.setattr(pd.DataFrame, "to_excel", lambda self, writer, **kw: got.append((self.copy(), kw["index"])))
    return got


def test_to_excel_trims_columns_without_sheets(tmp_path, monkeypatch):
    pd = pytest.importorskip("pandas")
    from dvc_dat.dat_tools import to_excel

    got = _written(monkeypatch)
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4], "c": ["x", "y"]})
    to_excel(df, title="t", folder=str(tmp_path), columns=["a", "c"], verbose=False)
    assert [list(frame.columns) for frame, _index in got] == [["a", "c"]]


def test_to_excel_summary_rows_keep_their_labels(tmp_path, monkeypatch):
    pd = pytest.importorskip("pandas")
    from dvc_dat.dat_tools import to_excel

    got = _written(monkeypatch)
    to_excel(pd.DataFrame({"a": [1, 3]}), title="t", folder=str(tmp_path), average=True, verbose=False)
    [(frame, index)] = got
    assert "Average" in list(frame.index) and index is True


def test_to_excel_show_runs_no_shell(tmp_path, monkeypatch):
    import os
    import subprocess

    pd = pytest.importorskip("pandas")
    from dvc_dat.dat_tools import to_excel

    shell, opened = [], []
    monkeypatch.setattr(os, "system", lambda cmd: shell.append(cmd) or 0)
    monkeypatch.setattr(subprocess, "Popen", lambda args, *a, **k: opened.append(args))
    title = 'x" $(touch pwned) "'
    to_excel(pd.DataFrame({"a": [1]}), title=title, folder=str(tmp_path), show=True, verbose=False)
    assert shell == [] and opened == [["open", str(tmp_path / f"{title}.xlsx")]]


def test_to_excel_docs_of_one_column_name_files_by_value(tmp_path):
    pd = pytest.importorskip("pandas")
    from dvc_dat.dat_tools import to_excel

    df = pd.DataFrame({"store": ["north", "south"], "a": [1, 2]})
    to_excel(df, title="t", folder=str(tmp_path), docs="store", verbose=False)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["t north.xlsx", "t south.xlsx"]


# --- 9: a cube over nested containers counts each dat once ----------------------------------------
def test_cube_counts_a_nested_containers_dats_once(world):
    pytest.importorskip("pandas")
    from dvc_dat.dat_tools import Cube

    kind = "dvc_dat.core.DatContainer"
    a = world.create({"dat": {"name": "A", "kind": kind}})
    world.create({"dat": {"name": "A/B", "kind": kind}})
    world.create({"dat": {"name": "A/B/C"}})
    world.create({"dat": {"name": "A/D"}})
    cube = Cube(dats=a, point_fns=[lambda d: {"leaf": d.get_path_name()}])
    assert sorted(p["leaf"] for p in cube.points) == ["A/B/C", "A/D"]


# --- 10: dat.run_time counts past a day -------------------------------------------------------------
def test_run_time_of_a_run_longer_than_a_day(world, monkeypatch):
    import time

    clock = iter([1000.0, 1000.0 + 25 * 3600 + 5.25])
    real = time.time
    monkeypatch.setattr(time, "time", lambda: next(clock, None) or real())

    def slow(dat):
        dat.save()
    world.ns.mount(at="slow_fn", value=slow)
    dat = world.run({"dat": {"do": "slow_fn", "name": "slow"}}) or world.load("slow")
    assert Dat.get(dat.run.get_results(), "dat.run_time") == "25:00:05.250"


# --- 6: moving or deleting a dat carries the dats inside it -----------------------------------------
def test_a_dat_inside_a_moved_dat_loads_by_its_urn(world):
    world.create({"dat": {"name": "c"}})
    child = world.create({"dat": {"name": "c/child"}, "x": 1})
    child.save()
    h = child._sha256()
    world.load("c").move("d")
    assert world.load(h).get_path_name() == "d/child"


def test_deleting_a_dat_drops_the_keys_of_the_dats_inside_it(world):
    world.create({"dat": {"name": "c"}})
    child = world.create({"dat": {"name": "c/child"}, "x": 1})
    child.save()
    h = child._sha256()
    world.load("c").delete()
    assert h not in world._read_index()
    with pytest.raises(KeyError):
        world.load(h)


# --- 7: a config path that does not exist is an error ------------------------------------------------
def test_load_dat_config_of_a_missing_file_is_refused(tmp_path):
    from dvc_dat import DatManager

    (tmp_path / ".datconfig.yaml").write_text("dat_folders: default_world\n")
    for missing in (tmp_path / "prod.datconfig.yaml", tmp_path / "nowhere" / "x.yaml"):
        with pytest.raises(FileNotFoundError):
            DatManager.load_dat_config(missing)
    new = tmp_path / "newproj"                  # a folder not made yet: the world found from it, as before
    assert DatManager.load_dat_config(new)._dat_folders == [str(tmp_path.resolve() / "default_world")]


# --- 11: a missing dependency whose name prefixes the module is not "no such module" ---------------
def test_a_missing_dependency_named_like_a_prefix_is_raised(tmp_path, monkeypatch):
    import sys

    from dvc_dat import Namespace
    from dvc_dat.core import _import_dotted

    (tmp_path / "coldpkgvision").mkdir()
    (tmp_path / "coldpkgvision" / "__init__.py").write_text("import coldpkg\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "coldpkgvision", raising=False)
    for load in (Namespace._load_static, _import_dotted):
        with pytest.raises(ModuleNotFoundError) as e:
            load("coldpkgvision.models.f")
        assert e.value.name == "coldpkg"


# --- 16: merge_dicts(inplace=True) merges every dict into the first --------------------------------
def test_merge_dicts_inplace_of_three():
    from dvc_dat.core import merge_dicts

    a, b, c = {"x": 1}, {"y": 2}, {"z": 3}
    out = merge_dicts(a, b, c, inplace=True)
    assert out is a and a == {"x": 1, "y": 2, "z": 3}
    first = {"x": 1}
    assert merge_dicts(first, b, c) == {"x": 1, "y": 2, "z": 3} and first == {"x": 1}


# --- 17: --info and the ledger lookup read the config the world was built from ---------------------
def test_info_names_a_config_under_another_name(tmp_path, capsys):
    from dvc_dat import DatManager, Namespace, do

    (tmp_path / "lab.yaml").write_text("dat_folders: labdata\n")
    (tmp_path / ".datconfig.yaml").write_text("dat_folders: other\n")
    saved = Dat.manager
    Dat.manager = DatManager.load_dat_config(tmp_path / "lab.yaml", ns=Namespace())
    try:
        assert do._config_file(None) == tmp_path / "lab.yaml"
        assert do._cmd_info([]) == 0
    finally:
        Dat.manager = saved
    out = capsys.readouterr().out
    assert str(tmp_path / "lab.yaml") in out and "dat_folders: labdata" in out


# --- 12: a sealed dat's refusal recommends only what works ----------------------------------------
def test_a_sealed_dats_run_refusal_does_not_recommend_a_copy(world):
    world.ns.mount(at="noop_fn", value=lambda dat: None)
    d = world.create({"dat": {"do": "noop_fn", "name": "s"}})
    d.save()
    with pytest.raises(RuntimeError) as e:
        world._execute(d)
    assert "sealed" in str(e.value) and "copy" not in str(e.value)
    with pytest.raises(RuntimeError):            # what a copy would give: sealed too
        world._execute(d.copy("s2"))


@pytest.mark.parametrize("mode", ["hardlink", "copy"])
def test_materialise_re_places_an_unstamped_folder_an_older_release_left(tmp_path, mode):
    import os

    store, files = _stored(tmp_path)
    dest = tmp_path / f"legacy-{mode}"
    dest.mkdir()
    for rel, h in files.items():                    # as 3.2.0 left it: hardlinks to the blobs (or copies), no stamp
        if mode == "hardlink":
            os.link(store.path(h), dest / rel)
        else:
            (dest / rel).write_bytes(store.path(h).read_bytes())
    Dat._materialise("ab" * 32, files, store, str(dest))       # the same value again
    other = {"_spec_.yaml": files["_spec_.yaml"]}
    Dat._materialise("cd" * 32, other, store, str(dest))       # re-pointed to another
    assert sorted(p.name for p in dest.iterdir()) == ["_spec_.yaml"]


def test_materialise_never_trusts_a_stale_stamp(tmp_path):
    import shutil

    store, files = _stored(tmp_path)
    dest = tmp_path / "reused"
    Dat._materialise("ab" * 32, files, store, str(dest))
    shutil.rmtree(dest)                                         # the stamp row stays behind
    (dest / "notes").mkdir(parents=True)
    (dest / "notes" / "thesis.txt").write_text("months of work\n")
    with pytest.raises(FileExistsError):
        Dat._materialise("ab" * 32, files, store, str(dest))
    assert (dest / "notes" / "thesis.txt").read_text() == "months of work\n"


# --- 4: the hash-named folder is checked again on every load -----------------------------------
def test_unnamed_materialise_rebuilds_an_edited_folder(tmp_path):
    store, files = _stored(tmp_path)
    dest = Dat._materialise("cd" * 32, files, store)
    (dest / "out.txt").write_text("EDITED after the load\n")
    (dest / "extra.txt").write_text("stray\n")
    again = Dat._materialise("cd" * 32, files, store)
    assert sorted(p.name for p in again.iterdir()) == ["_spec_.yaml", "out.txt"]
    assert (again / "out.txt").read_text() == "sealed bytes\n"


# --- follow-ups: the claim -----------------------------------------------------------------------
def test_increment_whose_rival_claimed_and_dropped_the_folder_counts_on(world, monkeypatch, tmp_path):
    import os

    real, raced = os.mkdir, []

    def mkdir(p, *a, **k):
        if os.fspath(p).endswith(os.sep + "r") and not raced:      # a rival's claim, then its failed create's cleanup
            raced.append(p)
            raise FileExistsError(p)
        return real(p, *a, **k)
    monkeypatch.setattr(os, "mkdir", mkdir)
    d = world.create({"dat": {"name": "r", "target_exists": "increment"}, "v": 1})
    assert raced and Path(d.get_path(), "_spec_.yaml").exists()


def test_a_place_override_that_raises_leaves_no_claimed_folder(tmp_path):
    from dvc_dat import DatManager, Namespace

    class Picky(DatManager):
        def _place(self, path_spec, name_at, **kw):
            super()._place(path_spec, name_at, **kw)
            raise RuntimeError("the project's own check failed")

    data = tmp_path / "data"
    (data / "runs").mkdir(parents=True)
    m = Picky(dat_folders=[str(data)], art_folder=str(tmp_path / "art"), ns=Namespace())
    with pytest.raises(RuntimeError):
        m.create({"dat": {"name": "runs/a/b"}, "v": 1})
    assert sorted(p.name for p in data.iterdir()) == ["runs"] and list((data / "runs").iterdir()) == []
