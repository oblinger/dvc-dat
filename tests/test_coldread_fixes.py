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

    store, files, _h = _stored_value(tmp_path)                # a value a release placed: its manifest is stored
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


# --- follow-ups: the hash folder's stamp, OS droppings, a folder judged by its whole tree ------------
def _stored_value(tmp_path, extra=None):
    """`_stored`, its manifest stored too, as a sealed dat's is: ``(store, files, h)``; ``extra``, ``{relpath:
    bytes}``, more files in the value."""
    from dvc_dat.ledger.codec import canonical, sha256
    from dvc_dat.ledger.store import file_sha

    store, files = _stored(tmp_path)
    for rel, data in (extra or {}).items():
        f = tmp_path / "extra" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        files[rel] = file_sha(f)
        store.put_path(f, files[rel])
    data = canonical({"files": files}).encode()
    h = sha256(data)
    (tmp_path / "manifest.json").write_bytes(data)
    store.put_path(tmp_path / "manifest.json", h)
    return store, files, h


def _unstamped_hash_folder(store, h, files, *, link=False):
    """`<art>/dats/<16 hex>/` as a release before stamps left it: the blobs' bytes, no stamp."""
    import os

    dest = store.dats / h[:16]
    dest.mkdir(parents=True)
    for rel, fh in files.items():
        if link:
            os.link(store.path(fh), dest / rel)
        else:
            (dest / rel).write_bytes(store.path(fh).read_bytes())
    return dest


def test_unnamed_materialise_never_stamps_an_edit_it_did_not_place(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = _unstamped_hash_folder(store, h, files)
    (dest / "out.txt").write_text("EDITED\n")
    (dest / "_spec_.yaml").unlink()                          # one file missing: filled in, the edit beside it
    again = Dat._materialise(h, files, store)
    assert (again / "out.txt").read_text() == "sealed bytes\n"
    assert (Dat._materialise(h, files, store) / "out.txt").read_text() == "sealed bytes\n"


@pytest.mark.parametrize("link", [False, True])
def test_unnamed_materialise_checks_an_unstamped_folder_once(tmp_path, link):
    import os

    store, files, h = _stored_value(tmp_path)
    dest = _unstamped_hash_folder(store, h, files, link=link)
    (dest / "out.txt").unlink()
    (dest / "out.txt").write_text("EDITED, nothing missing\n")
    Dat._materialise(h, files, store)
    assert (dest / "out.txt").read_text() == "sealed bytes\n"
    assert set(store.stamps(dest)) == set(files)             # checked, then stamped
    assert not any(os.path.samefile(dest / rel, store.path(fh)) for rel, fh in files.items())


def test_unnamed_materialise_stamps_an_unstamped_folder_it_finds_whole(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = _unstamped_hash_folder(store, h, files)
    inode = (dest / "out.txt").stat().st_ino
    Dat._materialise(h, files, store)
    assert (dest / "out.txt").stat().st_ino == inode and set(store.stamps(dest)) == set(files)


def _droppings(dest):
    (dest / ".DS_Store").write_bytes(b"\0Bud1")
    (dest / "__pycache__").mkdir()
    (dest / "__pycache__" / "mod.cpython-311.pyc").write_bytes(b"\x0d\x0d")


def test_a_same_hash_reload_ignores_os_droppings(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = tmp_path / "alias"
    Dat._materialise(h, files, store, str(dest))
    _droppings(dest)
    inode = (dest / "out.txt").stat().st_ino
    Dat._materialise(h, files, store, str(dest))             # the same run again
    assert (dest / "out.txt").stat().st_ino == inode
    unnamed = Dat._materialise(h, files, store)
    _droppings(unnamed)
    inode = (unnamed / "out.txt").stat().st_ino
    assert (Dat._materialise(h, files, store) / "out.txt").stat().st_ino == inode     # not rebuilt


@pytest.mark.parametrize("rel", ["notes.txt", "__pycache__/notes.txt", "sub/.DS_Store", "sub/__pycache__/m.pyc"])
def test_a_users_file_beside_droppings_is_still_refused(tmp_path, rel):
    store, files, h = _stored_value(tmp_path)
    dest = tmp_path / "alias"
    Dat._materialise(h, files, store, str(dest))
    _droppings(dest)
    (dest / rel).parent.mkdir(parents=True, exist_ok=True)
    (dest / rel).write_text("mine\n")
    with pytest.raises(FileExistsError):
        Dat._materialise("cd" * 32, {"_spec_.yaml": files["_spec_.yaml"]}, store, str(dest))   # re-pointed
    assert (dest / rel).read_text() == "mine\n"


def test_materialise_at_an_absolute_path_keeps_a_folder_of_empty_files_and_links(tmp_path):
    import os

    store, files, h = _stored_value(tmp_path)
    (tmp_path / "empty").write_bytes(b"")
    from dvc_dat.ledger.store import file_sha
    store.put_path(tmp_path / "empty", file_sha(tmp_path / "empty"))     # the store holds the empty blob
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for case in ("files", "dir", "link"):
        mine = tmp_path / f"mine-{case}"
        mine.mkdir()
        if case == "files":
            (mine / "todo.txt").write_bytes(b"")
            (mine / "later.txt").write_bytes(b"")
        elif case == "dir":
            (mine / "drafts" / "2026").mkdir(parents=True)
        else:
            os.symlink(str(elsewhere), str(mine / "photos"))
        before = sorted(p.relative_to(mine).as_posix() for p in mine.rglob("*"))
        with pytest.raises(FileExistsError):
            Dat._materialise(h, files, store, str(mine))
        assert sorted(p.relative_to(mine).as_posix() for p in mine.rglob("*")) == before, case


def test_materialise_at_an_absolute_path_replaces_a_legacy_folder_only_when_it_is_a_stored_value(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = tmp_path / "legacy"
    dest.mkdir()
    (dest / "out.txt").write_bytes(store.path(files["out.txt"]).read_bytes())   # a stored file, under a name of
    with pytest.raises(FileExistsError):                                       # no stored value: the user's
        Dat._materialise(h, {"_spec_.yaml": files["_spec_.yaml"]}, store, str(dest))
    (dest / "_spec_.yaml").write_bytes(store.path(files["_spec_.yaml"]).read_bytes())    # now the value h, whole
    Dat._materialise("cd" * 32, {"_spec_.yaml": files["_spec_.yaml"]}, store, str(dest))
    assert sorted(p.name for p in dest.iterdir()) == ["_spec_.yaml"]


# --- second review: concurrent first loads, partial placements, leftovers ------------------------------
_LOAD = """
import json, sys, time
from pathlib import Path
from dvc_dat import Dat
from dvc_dat.ledger.store import ArtStore
root, h, files, start = json.loads(sys.argv[1])
while time.time() < start:
    pass
try:
    Dat._materialise(h, files, ArtStore(Path(root) / "art"))
    print("OK")
except BaseException as e:
    print(type(e).__name__, e)
"""


@pytest.mark.parametrize("mode", ["link", "edited"])
def test_concurrent_first_loads_of_an_unstamped_hash_folder_all_succeed(tmp_path, mode):
    import json
    import os
    import subprocess
    import sys
    import time

    store, files, h = _stored_value(tmp_path, {f"f{i:02d}.bin": os.urandom(200_000) for i in range(30)})
    dest = _unstamped_hash_folder(store, h, files, link=mode == "link")
    if mode == "edited":
        (dest / "out.txt").unlink()
        (dest / "out.txt").write_text("EDITED\n")
    arg = json.dumps([str(tmp_path), h, files, time.time() + 3.0])
    procs = [subprocess.Popen([sys.executable, "-c", _LOAD, arg], stdout=subprocess.PIPE, text=True)
             for _ in range(6)]
    got = [p.communicate(timeout=60)[0].strip() for p in procs]
    assert got == ["OK"] * 6
    assert (dest / "out.txt").read_text() == "sealed bytes\n"
    assert sorted(p.name for p in store.dats.iterdir()) == [h[:16]]


def test_a_same_hash_rerun_refills_a_placed_file_the_user_deleted(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = tmp_path / "alias"
    Dat._materialise(h, files, store, str(dest))
    (dest / "out.txt").unlink()
    Dat._materialise(h, files, store, str(dest))
    assert (dest / "out.txt").read_text() == "sealed bytes\n"


def test_a_rerun_completes_an_absolute_placement_that_was_killed(tmp_path, monkeypatch):
    store, files, h = _stored_value(tmp_path)
    dest = tmp_path / "alias"
    real, n = type(store).get_to, []

    def dies(self, fh, p):
        if n:
            raise KeyboardInterrupt("killed mid-placement")
        n.append(p)
        return real(self, fh, p)
    monkeypatch.setattr(type(store), "get_to", dies)
    with pytest.raises(KeyboardInterrupt):
        Dat._materialise(h, files, store, str(dest))
    monkeypatch.setattr(type(store), "get_to", real)
    Dat._materialise(h, files, store, str(dest))
    assert sorted(p.name for p in dest.iterdir()) == sorted(files)


def test_a_legacy_absolute_folder_of_a_value_holding_a_ds_store_is_re_pointed(tmp_path):
    import os

    store, files, h = _stored_value(tmp_path, {".DS_Store": b"\0Bud1"})
    dest = tmp_path / "legacy"
    dest.mkdir()
    for rel, fh in files.items():
        os.link(store.path(fh), dest / rel)
    Dat._materialise("cd" * 32, {"_spec_.yaml": files["_spec_.yaml"]}, store, str(dest))
    assert sorted(p.name for p in dest.iterdir()) == ["_spec_.yaml"]


def test_a_killed_placements_temp_file_does_not_stay(tmp_path):
    store, files, h = _stored_value(tmp_path)
    unnamed = Dat._materialise(h, files, store)
    (unnamed / "out.txt.tmp-deadbeef").write_text("partial")
    assert "out.txt.tmp-deadbeef" not in [p.name for p in Dat._materialise(h, files, store).iterdir()]
    dest = tmp_path / "alias"
    Dat._materialise(h, files, store, str(dest))
    (dest / "out.txt.tmp-0a1b2c3d").write_text("partial")
    assert sorted(p.name for p in Dat._materialise(h, files, store, str(dest)).iterdir()) == sorted(files)


def test_an_unstamped_hash_folder_of_strays_is_never_served_with_them(tmp_path):
    store, files, h = _stored_value(tmp_path)
    dest = store.dats / h[:16]
    dest.mkdir(parents=True)
    (dest / "evil.py").write_text("x")
    assert sorted(p.name for p in Dat._materialise(h, files, store).iterdir()) == sorted(files)


def test_a_symlinked_absolute_path_is_refused_naming_the_symlink(tmp_path):
    import os

    store, files, h = _stored_value(tmp_path)
    (tmp_path / "bigdrive").mkdir()
    os.symlink(str(tmp_path / "bigdrive"), str(tmp_path / "out"))
    with pytest.raises(FileExistsError, match="is a symlink"):
        Dat._materialise(h, files, store, str(tmp_path / "out"))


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


@pytest.mark.parametrize("target_exists", ["error", "use", "overwrite"])
def test_create_at_a_name_that_is_a_file_is_refused(world, tmp_path, target_exists):
    import signal

    (tmp_path / "data" / "r").write_text("a regular file")

    class Looping(BaseException):           # not an OSError, which the loop may swallow
        pass

    def stuck(*_a):
        raise Looping("create is looping")
    old = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(5)
    try:
        with pytest.raises(FileExistsError):
            world.create({"dat": {"name": "r/", "target_exists": target_exists}, "v": 1})
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    assert (tmp_path / "data" / "r").read_text() == "a regular file"


# --- burn: races between creators, loads and cleanups ----------------------------------------------
_RUN_HELD = """
import json, os, sys
from dvc_dat import DatManager, Namespace
data, mods = json.loads(sys.argv[1])
sys.path.insert(0, mods)
m = DatManager(dat_folders=[data], ns=Namespace())
m.run({"dat": {"name": "job", "do": "held.work", "target_exists": "use"}})
print("ran")
"""

_HELD_MODULE = """
import os, time
here = os.path.dirname(__file__)
open(os.path.join(here, "ready"), "w").close()      # the creator has made the dat and is loading dat.do
for _ in range(600):
    if os.path.exists(os.path.join(here, "go")):
        break
    time.sleep(0.05)

def work(dat):
    open(os.path.join(dat.get_path(), "out.txt"), "w").write("result\\n")
"""


def test_use_refuses_a_dat_another_process_has_made_and_not_yet_run(tmp_path):
    import json
    import subprocess
    import sys
    import time

    from dvc_dat import DatManager, Namespace

    data, mods = tmp_path / "data", tmp_path / "mods"
    mods.mkdir()
    (mods / "held.py").write_text(_HELD_MODULE)
    a = subprocess.Popen([sys.executable, "-c", _RUN_HELD, json.dumps([str(data), str(mods)])],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(600):
            if (mods / "ready").exists() or a.poll() is not None:
                break
            time.sleep(0.05)
        assert (mods / "ready").exists(), a.communicate(timeout=5)
        m = DatManager(dat_folders=[str(data)], ns=Namespace())
        spec = {"dat": {"name": "job", "do": "held.work", "target_exists": "use"}}
        with pytest.raises(Exception) as e:
            m.run(spec)                         # A's spec is written, its run not started
        assert isinstance(e.value.__cause__, ValueError) and "half-made" in str(e.value.__cause__)
    finally:
        (mods / "go").touch()
        out, err = a.communicate(timeout=60)
    assert out.strip() == "ran", err
    again = m.run(spec)
    assert (Path(again.get_path()) / "out.txt").read_text() == "result\n"


def test_use_never_reads_a_spec_being_written(world, monkeypatch, tmp_path):
    real, seen = Path.write_text, []

    def write_text(self, text, *a, **k):
        if self.name.startswith("_spec_.yaml") and not seen:
            real(self, text[: len(text) // 2], *a, **k)        # the write is half done
            with pytest.raises(ValueError, match="half-made"):
                world.create({"dat": {"name": "w", "target_exists": "use"}})
            seen.append(self)
        return real(self, text, *a, **k)
    monkeypatch.setattr(Path, "write_text", write_text)
    made = world.create({"dat": {"name": "w"}, "v": 1})
    assert seen and made.get_spec()["v"] == 1


def test_a_failed_creates_cleanup_keeps_the_real_error_when_a_rival_fills_the_parent(world, monkeypatch, tmp_path):
    import os

    real = os.rmdir

    def rmdir(p, *a, **k):
        if os.fspath(p) == str(tmp_path / "data" / "runs" / "new"):
            os.mkdir(os.path.join(p, "y"))      # another creator claims its folder under the shared parent
        return real(p, *a, **k)
    monkeypatch.setattr(os, "rmdir", rmdir)
    with pytest.raises(TypeError):
        world.create({"dat": {"name": "runs/new/x"}, "v": object()})
    assert (tmp_path / "data" / "runs" / "new" / "y").is_dir()


def test_a_create_whose_parent_a_rivals_cleanup_removed_settles_again(world, monkeypatch, tmp_path):
    import os

    real, raced = os.mkdir, []

    def mkdir(p, *a, **k):
        if os.fspath(p) == str(tmp_path / "data" / "runs" / "new" / "x") and not raced:
            raced.append(p)
            os.rmdir(os.path.dirname(p))        # a failed create's cleanup removes the parent just made
        return real(p, *a, **k)
    monkeypatch.setattr(os, "mkdir", mkdir)
    d = world.create({"dat": {"name": "runs/new/x"}, "v": 1})
    assert raced and Path(d.get_path(), "_spec_.yaml").exists()


def test_create_under_a_dangling_symlinked_parent_is_refused(world, tmp_path):
    import os
    import signal

    os.symlink(str(tmp_path / "unmounted"), str(tmp_path / "data" / "link"))

    class Looping(BaseException):
        pass

    def stuck(*_a):
        raise Looping("create is looping")
    old = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(5)
    try:
        with pytest.raises(FileNotFoundError):
            world.create({"dat": {"name": "link/x/r"}, "v": 1})
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def test_a_load_of_an_alias_keeps_a_subdat_being_placed_inside_it(tmp_path):
    from dvc_dat.ledger.store import ArtStore, file_sha

    store = ArtStore(tmp_path / "art")

    def stored(**texts):
        files = {}
        for name, text in texts.items():
            f = tmp_path / "src"
            f.write_text(text)
            h = file_sha(f)
            store.put_path(f, h)
            files[name] = h
        return files
    parent = stored(**{"_spec_.yaml": "dat: {kind: dvc_dat.core.Dat}\n", "out.txt": "parent\n"})
    child = stored(**{"A.bin": "sorts before the spec\n", "_result_.yaml": "dat: {}\n",
                      "_spec_.yaml": "dat: {kind: dvc_dat.core.Dat}\nx: 1\n", "z.txt": "child\n"})
    Dat._materialise("aa" * 32, parent, store, "a")
    real, calls = store.get_to, []

    def get_to(h, dest):
        real(h, dest)
        calls.append(dest)
        if len(calls) == 1:                     # another process loads the alias `a` (its lock is another file)
            Dat._materialise("aa" * 32, parent, store, "a")
    store.get_to = get_to
    d = Dat._materialise("bb" * 32, dict(sorted(child.items())), store, "a/b")
    assert sorted(p.name for p in d.iterdir()) == sorted(child)


@pytest.mark.parametrize("what", ["symlink", "file"])
def test_re_pointing_a_named_view_that_is_a_symlink_or_a_file_leaves_nothing_aside(tmp_path, what):
    import os

    store, files = _stored(tmp_path)
    store.dats.mkdir(parents=True)
    if what == "symlink":
        (tmp_path / "elsewhere").mkdir()
        (store.dats / "games").symlink_to(tmp_path / "elsewhere")
    else:
        (store.dats / "games").write_text("not a folder\n")
    d = Dat._materialise("ab" * 32, files, store, "games")
    assert os.listdir(store.dats) == ["games"] and not d.is_symlink()
    assert sorted(p.name for p in d.iterdir()) == ["_spec_.yaml", "out.txt"]


@pytest.mark.parametrize("name", [".ledgers/root", ".ledgers/root/art"])
def test_overwrite_never_deletes_the_root_ledger(world, tmp_path, name):
    led = tmp_path / "data" / ".ledgers" / "root"
    (led / "art").mkdir(parents=True)
    (led / "ledger.db").write_text("rows")
    (led / "art" / "blob").write_text("blob")
    with pytest.raises(ValueError, match="ledger"):
        world.create({"dat": {"name": name, "target_exists": "overwrite"}})
    assert (led / "ledger.db").read_text() == "rows" and (led / "art" / "blob").read_text() == "blob"


def test_a_rerun_never_empties_the_target_of_a_symlinked_run_folder(world, tmp_path):
    import os

    world.ns.mount(at="noop", value=lambda dat: None)
    d = world.create({"dat": {"name": "r", "do": "noop"}})
    mine = tmp_path / "mine"
    mine.mkdir()
    (mine / "thesis.txt").write_text("months of work\n")
    os.symlink(str(mine), os.path.join(d.get_path(), "run"))
    with pytest.raises(FileExistsError, match="symlink"):
        world._execute(d)
    assert (mine / "thesis.txt").read_text() == "months of work\n"


def test_overwrite_never_deletes_the_root_ledger_named_in_another_case(world, tmp_path):
    led = tmp_path / "data" / ".ledgers" / "root"
    led.mkdir(parents=True)
    (led / "ledger.db").write_text("rows")
    if not (tmp_path / "data" / ".LEDGERS").exists():
        pytest.skip("a case-sensitive filesystem: .LEDGERS is another folder")
    with pytest.raises(ValueError, match="ledger"):
        world.create({"dat": {"name": ".LEDGERS/root", "target_exists": "overwrite"}})
    assert (led / "ledger.db").read_text() == "rows"


def test_re_pointing_a_named_view_that_is_a_symlink_leaves_its_targets_subdats(tmp_path):
    import os

    store, files = _stored(tmp_path)
    store.dats.mkdir(parents=True)
    mine = tmp_path / "elsewhere"
    for rel, text in {"_spec_.yaml": "dat: {kind: dvc_dat.core.Dat}\n", "notes.txt": "mine\n",
                      "sub/_spec_.yaml": "dat: {kind: dvc_dat.core.Dat}\n", "sub/out.txt": "a subdat\n",
                      "deep/er/_spec_.yaml": "dat: {kind: dvc_dat.core.Dat}\n"}.items():
        (mine / rel).parent.mkdir(parents=True, exist_ok=True)
        (mine / rel).write_text(text)

    def tree():
        return {p.relative_to(mine).as_posix(): p.read_bytes() if p.is_file() else None for p in mine.rglob("*")}
    before = tree()
    (store.dats / "games").symlink_to(mine)
    d = Dat._materialise("ab" * 32, files, store, "games")
    assert tree() == before
    assert os.listdir(store.dats) == ["games"] and not d.is_symlink()
    assert sorted(p.name for p in d.iterdir()) == ["_spec_.yaml", "out.txt"]
