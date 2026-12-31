"""The kept cache (`kept.Kept`: seal records and kept blobs) and the art store (`store.ArtStore`, `place`,
`FileSink`, the SQLite store's refusals), held to their docstrings at their edges.

The seal path that writes these is in `test_seal_record.py` and `test_stream.py`; here each piece is driven
directly: missing entries, unreadable records, purge's age grammar and cut-off, a part whose bytes do not match its
name, a sink abandoned mid-write, a store opened read-only, a prefix query over unicode and slash-bearing subjects.
"""

import datetime as dt
import hashlib
import io
import json
import os
import sqlite3
import threading

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from dvc_dat.ledger import LedgerError, LockTimeout
from dvc_dat.ledger import kept as kept_mod
from dvc_dat.ledger.env import Checkout, Env
from dvc_dat.ledger.kept import Kept, SealedFn, SealedRef, age, env_from, env_record, preds_from, preds_record
from dvc_dat.ledger.store import (ArtStore, Changed, FileSink, ReadOnlyArt, SqliteStore, file_sha, index_name, place,
                                  stamp_holds)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stamp(days_ago: float = 0) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)).isoformat()


def record(**kw):
    rec = {"hash": sha(b"x"), "kind": "k.Plain", "sealed_at": stamp()}
    rec.update(kw)
    return rec


# -- kept: entries, listing, purge ----------------------------------------------------------------------------------


def test_an_empty_cache_lists_nothing_and_purges_nothing(tmp_path):
    k = Kept(tmp_path / "none")
    assert k.listing() == [] and k.purge(dt.timedelta(0)) == [] and k.for_path(tmp_path) is None


def test_root_is_dat_kept_else_the_user_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("DAT_KEPT", str(tmp_path / "k"))
    assert kept_mod.root() == tmp_path / "k" and Kept().root == tmp_path / "k"
    monkeypatch.delenv("DAT_KEPT")
    assert kept_mod.root().parts[-3:] == (".cache", "dvc-dat", "kept")


def test_an_unkept_seal_writes_a_record_with_no_parts(tmp_path):
    k = Kept(tmp_path)
    e = k.seal(record())
    got = k.entry(e)
    assert got["entry"] == e and got["kept"] is False and got["parts"] == [] and "bytes" not in got
    assert [x["entry"] for x in k.listing()] == [e]


def test_a_missing_entry_and_blob_are_key_errors(tmp_path):
    k = Kept(tmp_path)
    with pytest.raises(KeyError, match="no readable kept entry"):
        k.entry("nope")
    with pytest.raises(KeyError, match="not in the kept cache"):
        k.get(sha(b"nope"))
    k.drop("nope")                      # forgetting what is not there is no error


def test_a_kept_seal_places_its_parts_and_counts_distinct_bytes(tmp_path):
    k = Kept(tmp_path / "k")
    with k.sink() as s:
        s.write(b"head")
    src = tmp_path / "part"
    src.write_bytes(b"part-bytes")
    e = k.seal(record(hash=s.hash), keep=True, parts=[(sha(b"part-bytes"), src), (sha(b"part-bytes"), src),
                                                      (sha(b"opened"), lambda: io.BytesIO(b"opened"))])
    got = k.entry(e)
    assert got["kept"] and got["parts"] == [sha(b"part-bytes")] * 2 + [sha(b"opened")]
    assert got["bytes"] == len(b"head") + len(b"part-bytes") + len(b"opened")
    assert k.get(sha(b"opened")) == b"opened" and k.get(s.hash) == b"head"


def test_a_kept_seal_whose_encoding_was_not_written_is_refused(tmp_path):
    k = Kept(tmp_path)
    with pytest.raises(KeyError, match="not in the kept cache"):
        k.seal(record(), keep=True)
    assert k.listing() == []


def test_a_kept_part_whose_bytes_changed_is_refused(tmp_path):
    k = Kept(tmp_path / "k")
    with k.sink() as s:
        s.write(b"head")
    src = tmp_path / "part"
    src.write_bytes(b"changed")
    with pytest.raises(Changed):
        k.seal(record(hash=s.hash), keep=True, parts=[(sha(b"original"), src)])
    assert k.listing() == [] and not (k.root / "blobs" / sha(b"original")).exists()


def test_an_unkept_seal_of_a_folder_replaces_only_its_unkept_records(tmp_path):
    k = Kept(tmp_path / "k")
    with k.sink() as s:
        s.write(b"x")
    kept = k.seal(record(hash=s.hash, path="/data/a"), keep=True)
    first = k.seal(record(path="/data/a"))
    other = k.seal(record(path="/data/b"))
    second = k.seal(record(path="/data/a"))
    assert {e["entry"] for e in k.listing()} == {kept, other, second} and first != second


def test_for_path_is_the_latest_record_of_the_resolved_folder(tmp_path):
    k = Kept(tmp_path / "k")
    d = tmp_path / "d"
    d.mkdir()
    k.seal(record(path=str(d.resolve()), sealed_at=stamp(2)))
    later = k.seal(record(path=str(d.resolve()), kept=True, sealed_at=stamp(1)), keep=False)
    assert k.for_path(d)["entry"] == later
    assert k.for_path(tmp_path / "d" / ".." / "d")["entry"] == later


def test_an_unreadable_record_is_listed_not_fatal(tmp_path):
    k = Kept(tmp_path)
    good = k.seal(record())
    (k.root / "sealed" / "broken.json").write_text("{not json")
    rows = {e["entry"]: e for e in k.listing()}
    assert rows["broken"]["kind"] == "<unreadable>" and rows["broken"]["bytes"] == 0 and good in rows


@pytest.mark.parametrize("text", ["[]", "null", "3", '"s"'])
def test_a_record_that_is_json_but_not_an_object_is_unreadable(tmp_path, text):
    k = Kept(tmp_path)
    k.seal(record())
    (k.root / "sealed" / "odd.json").write_text(text)
    assert {e["entry"]: e["kind"] for e in k.listing()}["odd"] == "<unreadable>"
    with pytest.raises(KeyError, match="no readable kept entry"):
        k.entry("odd")


def test_listing_is_oldest_first(tmp_path):
    k = Kept(tmp_path)
    late = k.seal(record(sealed_at=stamp(1)))
    early = k.seal(record(sealed_at=stamp(3)))
    middle = k.seal(record(sealed_at=stamp(2)))
    assert [e["entry"] for e in k.listing()] == [early, middle, late]


def aged(monkeypatch, paths, seconds):
    """Each of ``paths`` stats as placed ``seconds`` earlier than it was: a ctime cannot be set back on disk."""
    import types
    from pathlib import Path

    real, older = Path.stat, {str(p) for p in paths}

    def stat(self, *a, **kw):
        st = real(self, *a, **kw)
        if str(self) not in older:
            return st
        return types.SimpleNamespace(st_mode=st.st_mode, st_size=st.st_size, st_mtime=st.st_mtime - seconds,
                                     st_ctime=st.st_ctime - seconds)
    monkeypatch.setattr(Path, "stat", stat)


def test_purge_keeps_a_part_placed_a_moment_ago_from_an_old_source(tmp_path):
    k = Kept(tmp_path / "k")
    src = tmp_path / "old_part"
    src.write_bytes(b"part of a seal still writing its entry")
    day_ago = dt.datetime.now().timestamp() - 86400
    os.utime(src, (day_ago, day_ago))
    h = file_sha(src)
    place(src, k._blob_path(h), h)                  # as `seal(keep=True)` does, before its record is written
    k.purge(age("14d"))
    assert k._blob_path(h).exists()


_SEAL_HELD = """
import json, sys
from dvc_dat.ledger.kept import Kept
root, rec, reused, new_part = json.loads(sys.argv[1])
k = Kept(root)
with k.sink() as s:
    s.write(json.dumps({"files": {"a": reused, "b": new_part}}).encode())

def parts():
    yield reused, root + "/../part_a"
    print("placed", flush=True)               # the reused blobs are found, the entry not yet written
    sys.stdin.readline()
    yield new_part, root + "/../part_b"
print(k.seal(dict(rec, hash=s.hash), keep=True, parts=parts()), flush=True)
"""

_PURGE_LATER = """
import datetime as dt, json, sys
import dvc_dat.ledger.kept as kept
root, settled = json.loads(sys.argv[1])
real = kept._dt.datetime

class Later(real):                              # this process reads the clock an hour on from `settled`
    @classmethod
    def now(cls, tz=None):
        return real.fromtimestamp(settled + 3600, tz)
kept._dt.datetime = Later
print(kept.Kept(root).purge(dt.timedelta(days=7)), flush=True)
"""


def test_purge_keeps_the_blobs_a_concurrent_seal_reuses(tmp_path):
    import subprocess
    import sys
    import time

    k = Kept(tmp_path / "k")
    (tmp_path / "part_a").write_bytes(b"a part sealed before")
    (tmp_path / "part_b").write_bytes(b"a new part")
    a, b = sha(b"a part sealed before"), sha(b"a new part")
    with k.sink() as s:
        s.write(json.dumps({"files": {"a": a, "b": b}}).encode())
    place(tmp_path / "part_a", k._blob_path(a), a)
    old = k.seal(record(hash=s.hash, sealed_at=stamp(20)), keep=True, parts=[(a, tmp_path / "part_a")])
    time.sleep(0.05)
    settled = time.time()                       # the purge below reads every blob placed before this as an hour old
    time.sleep(0.05)
    sealer = subprocess.Popen([sys.executable, "-c", _SEAL_HELD,
                               json.dumps([str(k.root), record(sealed_at=stamp()), a, b])],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert sealer.stdout.readline().strip() == "placed", sealer.stderr.read()
        purge = subprocess.run([sys.executable, "-c", _PURGE_LATER, json.dumps([str(k.root), settled])],
                               capture_output=True, text=True, timeout=60)
        assert purge.stdout.strip() == repr([old]), purge.stderr
    finally:
        out, err = sealer.communicate("\n", timeout=60)
    assert sealer.returncode == 0, err
    entry = k.entry(out.strip())
    for h in [entry["hash"], *entry["parts"]]:
        k.get(h)                                # held: the new entry names nothing purged


def test_purge_passes_over_a_temp_file_a_concurrent_seal_has_renamed(tmp_path, monkeypatch):
    from pathlib import Path

    k = Kept(tmp_path / "k")
    blobs = tmp_path / "k" / "blobs"
    blobs.mkdir(parents=True)
    tmp = blobs / f"{sha(b'x')}.tmp-0a1b2c3d"
    tmp.write_bytes(b"x")
    real = Path.iterdir

    def iterdir(self):
        listed = list(real(self))
        if self == blobs:
            tmp.replace(blobs / sha(b"x"))          # the seal's rename, just after the purge listed the folder
        return iter(listed)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    assert k.purge(dt.timedelta(days=7)) == []
    assert (blobs / sha(b"x")).exists()


def test_purge_drops_old_and_unreadable_entries_and_unnamed_settled_blobs(tmp_path, monkeypatch):
    k = Kept(tmp_path / "k")
    with k.sink() as s:
        s.write(b"old")
    old = k.seal(record(hash=s.hash, sealed_at=stamp(20)), keep=True)
    with k.sink() as s2:
        s2.write(b"new")
    new = k.seal(record(hash=s2.hash, sealed_at=stamp(1)), keep=True)
    (k.root / "sealed" / "broken.json").write_text("{")
    stray = k.root / "blobs" / sha(b"stray")
    stray.write_bytes(b"stray")
    fresh = k.root / "blobs" / sha(b"fresh")
    fresh.write_bytes(b"fresh")
    aged(monkeypatch, (k.blob(s.hash), stray), 7200)
    gone = k.purge(age("14d"))
    assert sorted(gone) == sorted([old, "broken"])
    assert [e["entry"] for e in k.listing()] == [new]
    assert not k.blob(s2.hash).parent.joinpath(s.hash).exists() and not stray.exists()
    assert fresh.exists(), "a blob younger than an hour may belong to a seal still writing its entry"


def test_purge_drops_a_record_with_no_or_a_bad_stamp(tmp_path):
    k = Kept(tmp_path)
    a = k.seal(record(sealed_at="not a time"))
    b = k.seal(record(sealed_at=stamp(0)))
    assert k.purge(age("1d")) == [a] and [e["entry"] for e in k.listing()] == [b]


@pytest.mark.parametrize("text, delta", [("14d", dt.timedelta(days=14)), ("12h", dt.timedelta(hours=12)),
                                         ("30m", dt.timedelta(minutes=30)), ("0d", dt.timedelta(0))])
def test_age(text, delta):
    assert age(text) == delta


@pytest.mark.parametrize("bad", ["", "14", "d", "14w", "-1d", "1.5d", " 14d", "14d "])
def test_age_refuses_anything_else(bad):
    with pytest.raises(ValueError, match="an age is"):
        age(bad)


def test_main_lists_purges_and_refuses(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DAT_KEPT", str(tmp_path / "k"))
    k = Kept()
    with k.sink() as s:
        s.write(b"abc")
    k.seal(record(hash=s.hash, sealed_at=stamp(30)), keep=True)
    k.seal(record(path="/data/a"))
    assert kept_mod.main([]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == f"2 sealed and never saved (1 kept) in {tmp_path / 'k'}"
    assert any(line.startswith(s.hash[:12]) and line.rstrip().endswith("k.Plain") for line in out)
    assert any(line.rstrip().endswith("/data/a") for line in out)
    assert kept_mod.main(["purge", "older=7d"]) == 0
    assert capsys.readouterr().out.strip() == f"purged 1 from {tmp_path / 'k'}"
    assert kept_mod.main(["purge"]) == 0 and "purged 0" in capsys.readouterr().out
    assert kept_mod.main(["purge", "1d", "extra"]) == 2
    assert kept_mod.main(["list"]) == 2 and "usage: just sealed" in capsys.readouterr().err


# -- kept: what a record holds ------------------------------------------------------------------------------------


def test_preds_round_trip_through_a_record():
    ref = SealedRef("ref:k.V:" + "a" * 64, "a" * 64, "a" * 64, None)
    preds = {"game": "G1", "n": 3, "x": 1.5, "ok": True, "none": None, "span": {"a": [1, 2]},
             "many": ["a", ref], "edge": ref}
    back = preds_from(json.loads(json.dumps(preds_record(preds))))
    assert {k: v for k, v in back.items() if k not in ("many", "edge")} == {k: preds[k] for k in back
                                                                          if k not in ("many", "edge")}
    assert back["many"][0] == "a" and isinstance(back["many"][1], SealedRef) and back["edge"].text == ref.text


@pytest.mark.parametrize("bad, match", [({"d": {"x": object()}}, "a dict of plain values"),
                                        ({"o": object()}, "a pred value is a str"),
                                        ({"b": b"bytes"}, "a pred value is a str")])
def test_preds_record_refuses_what_json_cannot_hold(bad, match):
    with pytest.raises(TypeError, match=match):
        preds_record(bad)


def test_a_sealed_ref_and_fn_round_trip():
    r = SealedRef("ref:k.V:" + "b" * 64, None, "b" * 64, "best")
    f = SealedFn("pkg.f", "db/code/abc", [("db/repo", "r")])
    assert repr(r) == "best" and repr(SealedRef("t", "s", None, None)) == "s" and repr(SealedRef("t", None, None, None)) == "t"
    back_r = kept_mod.ref_from(kept_mod.ref_record(r))
    back_f = kept_mod.ref_from(kept_mod.ref_record(f))
    assert (back_r.text, back_r.subject, back_r.hash, back_r.name) == (r.text, None, r.hash, "best")
    assert back_f._code() == ("db/code/abc", [("db/repo", "r")]) and back_f.name == "pkg.f"
    with pytest.raises(TypeError, match="a dep is a Value, a Ref or an Fn"):
        kept_mod.ref_record("pkg.f")


def test_an_environment_round_trips_through_a_record(tmp_path):
    env = Env({"a": Checkout("1.0", "abc", True, tmp_path), "b": Checkout(None, "def", False, None)}, "linux",
              "m" * 16, {"host": "h"})
    back = env_from(json.loads(json.dumps(env_record(env))))
    assert back == env


# -- art store: place, sinks, blobs -----------------------------------------------------------------------------------


def test_place_from_an_opener_checks_the_hash_and_is_write_once(tmp_path):
    dest = tmp_path / "a" / "b" / "blob"
    assert place(lambda: io.BytesIO(b"data"), dest, sha(b"data")) is True
    assert dest.read_bytes() == b"data"
    assert place(lambda: io.BytesIO(b"other"), dest, sha(b"other")) is False and dest.read_bytes() == b"data"


def test_place_leaves_nothing_behind_on_a_hash_mismatch(tmp_path):
    src = tmp_path / "src"
    src.write_bytes(b"real")
    for source in (src, lambda: io.BytesIO(b"real")):
        dest = tmp_path / "out" / "blob"
        with pytest.raises(Changed) as e:
            place(source, dest, sha(b"claimed"))
        assert e.value.h == sha(b"claimed") and e.value.got == sha(b"real")
        assert not dest.exists() and list((tmp_path / "out").iterdir()) == []


def test_place_carries_mode_and_mtime_and_never_links(tmp_path):
    src = tmp_path / "src"
    src.write_bytes(b"bytes")
    os.chmod(src, 0o640)
    os.utime(src, (1_000_000, 1_000_000))
    dest = tmp_path / "dest"
    assert place(src, dest, sha(b"bytes"), durable=True)
    st = dest.stat()
    assert st.st_mode & 0o777 == 0o640 and st.st_mtime == 1_000_000 and not os.path.samefile(src, dest)
    src.write_bytes(b"later")
    assert dest.read_bytes() == b"bytes"


def test_a_sink_discarded_by_an_exception_leaves_no_file(tmp_path):
    art = ArtStore(tmp_path / "art")
    with pytest.raises(RuntimeError):
        with art.sink() as s:
            s.write(b"half")
            raise RuntimeError("stop")
    assert list((tmp_path / "art" / "tmp").iterdir()) == [] and not (tmp_path / "art" / "sha256").exists()


def test_a_sink_with_an_expected_hash_lands_nothing_on_a_mismatch(tmp_path):
    folder = tmp_path / "f"
    s = FileSink(folder, lambda h: folder / "by" / h, expect=sha(b"wanted"))
    s.write(b"got")
    s.close()
    assert not s.created and s.path is None and list(folder.iterdir()) == []
    s.close()                                   # a second close is nothing


def test_a_sink_whose_hash_is_held_lands_nothing_new(tmp_path):
    art = ArtStore(tmp_path / "art")
    with art.sink() as a:
        a.write(b"same")
    with art.sink() as b:
        b.write(b"same")
    assert a.created and not b.created and b.path is None
    assert list((tmp_path / "art" / "tmp").iterdir()) == []


def test_a_staged_sink_is_placed_or_discarded_by_its_owner(tmp_path):
    art = ArtStore(tmp_path / "art")
    with art.sink(staged=True) as s:
        s.write(b"staged")
    assert s.path.exists() and not art.exists(s.hash)
    assert art.put_staged(s.path, s.hash) is True and art.exists(s.hash)
    with art.sink(staged=True) as again:
        again.write(b"staged")
    assert art.put_staged(again.path, again.hash) is False and again.path.exists()
    again.discard()
    assert again.path is None and list((tmp_path / "art" / "tmp").iterdir()) == []


def test_open_and_get_to_of_a_missing_blob_name_it(tmp_path):
    art = ArtStore(tmp_path / "art")
    h = sha(b"absent")
    with pytest.raises(FileNotFoundError, match=h):
        art.open(h)
    with pytest.raises(FileNotFoundError, match=h):
        art.get_to(h, tmp_path / "out")


def test_fetching_fills_a_miss_in_this_thread_only(tmp_path):
    art = ArtStore(tmp_path / "art")
    h = sha(b"remote")
    calls = []

    def fetch(want, path):
        calls.append(want)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"remote")

    seen = {}

    def other():
        try:
            art.open(sha(b"elsewhere"))
        except FileNotFoundError:
            seen["other"] = "miss"

    with art.fetching(fetch):
        t = threading.Thread(target=other)
        t.start()
        t.join()
        with art.open(h) as f:
            assert f.read() == b"remote"
    assert calls == [h] and seen == {"other": "miss"}
    with art.fetching(lambda want, path: None):          # a fetch that puts nothing is still a miss
        with pytest.raises(FileNotFoundError):
            art.open(sha(b"never"))


def test_get_to_names_a_corrupt_blob(tmp_path):
    art = ArtStore(tmp_path / "art")
    h = sha(b"good")
    art.put_path(lambda: io.BytesIO(b"good"), h)
    art.path(h).chmod(0o644)
    art.path(h).write_bytes(b"bad!")
    art._fresh.clear()
    with pytest.raises(ValueError, match="is corrupt"):
        art.get_to(h, tmp_path / "out")
    assert not (tmp_path / "out").exists()
    assert art.mismatched() == [(h, sha(b"bad!"))]


def test_stamps_read_back_and_hold_only_while_the_file_is_untouched(tmp_path):
    art = ArtStore(tmp_path / "art")
    d = tmp_path / "folder"
    d.mkdir()
    (d / "a.txt").write_bytes(b"a")
    assert art.stamps(d) == {}
    art.stamp(d, {"a.txt": sha(b"a")})
    row = art.stamps(d)["a.txt"]
    assert stamp_holds(row, d / "a.txt", sha(b"a"))
    assert not stamp_holds(row, d / "a.txt", sha(b"b"))           # another hash
    assert not stamp_holds(row[:4], d / "a.txt", sha(b"a"))       # a short row
    assert not stamp_holds(None, d / "a.txt", sha(b"a"))
    assert not stamp_holds(row, d / "gone.txt", sha(b"a"))
    st = (d / "a.txt").stat()
    (d / "a.txt").write_bytes(b"A")
    os.utime(d / "a.txt", ns=(st.st_atime_ns, st.st_mtime_ns))      # mtime restored, ctime moved
    assert not stamp_holds(row, d / "a.txt", sha(b"a"))


def test_an_unreadable_stamp_file_is_no_stamp(tmp_path):
    art = ArtStore(tmp_path / "art")
    d = tmp_path / "folder"
    d.mkdir()
    (d / "a").write_bytes(b"a")
    art.stamp(d, {"a": sha(b"a")})
    path = art._stamp_path(d)
    for text in ("{", '{"files": []}', "[]", '{"other": 1}'):
        path.write_text(text)
        assert art.stamps(d) == {}


def test_a_read_only_art_store_reads_the_root_and_writes_the_overlay(tmp_path):
    root, overlay = tmp_path / "root", tmp_path / "overlay"
    ArtStore(root).put_path(lambda: io.BytesIO(b"in-root"), sha(b"in-root"))
    ro = ReadOnlyArt(root, overlay)
    assert ro.path(sha(b"in-root")).is_relative_to(root) and ro.exists(sha(b"in-root"))
    assert ro.path(sha(b"new")).is_relative_to(overlay) and ro.dats == overlay / "dats"
    assert ro.put_path(lambda: io.BytesIO(b"new"), sha(b"new"))
    assert (overlay / "sha256" / sha(b"new")[:2] / sha(b"new")).read_bytes() == b"new"
    assert ro.detach() == 0


# -- the SQLite store ---------------------------------------------------------------------------------------------


def test_file_sha_of_an_empty_and_a_multi_block_file(tmp_path):
    (tmp_path / "e").write_bytes(b"")
    big = os.urandom((1 << 20) + 17)
    (tmp_path / "b").write_bytes(big)
    assert file_sha(tmp_path / "e") == sha(b"") and file_sha(tmp_path / "b") == sha(big)


def test_index_name_is_stable_and_safe_for_any_predicate():
    assert index_name("a'b") == index_name("a'b") != index_name("ab")
    assert index_name("x").startswith("pred_") and len(index_name("x")) == len("pred_") + 16


def test_a_store_that_cannot_open_is_a_ledger_error(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "ledger.db").mkdir()             # a folder where the database file goes
    with pytest.raises(LedgerError, match="cannot open"):
        SqliteStore(tmp_path / "s")


def test_a_read_only_store_makes_nothing_and_refuses_a_write(tmp_path):
    s = SqliteStore(tmp_path / "s")
    with s.writer(5, locked=False) as w:
        w.insert(w.next_rev(), [("a", "p", "str:x", True)])
    ro = SqliteStore(tmp_path / "s", overlay=tmp_path / "ov")
    assert ro.read_only and ro.top() == 1 and ro.rows(1, subject="a")[0][2:] == ("a", "p", "str:x", True)
    with pytest.raises(sqlite3.OperationalError):
        with ro.writer(1, locked=False) as w:
            w.insert(w.next_rev(), [("b", "p", "str:y", True)])
    assert s.top() == 1
    absent = SqliteStore(tmp_path / "absent", overlay=tmp_path / "ov2")
    assert not (tmp_path / "absent").exists()
    with pytest.raises(LedgerError, match="refused a read"):
        absent.top()


@pytest.mark.parametrize("locked, error", [(True, LockTimeout), (False, LedgerError)])
def test_a_write_lock_not_had_in_time(tmp_path, locked, error):
    s = SqliteStore(tmp_path / "s")
    with s.writer(5, locked=False):
        with pytest.raises(error, match="write lock not had"):
            with s.writer(0.05, locked=locked):
                pass


def test_a_failed_write_rolls_back_and_a_closed_store_reopens(tmp_path):
    s = SqliteStore(tmp_path / "s")
    with pytest.raises(RuntimeError):
        with s.writer(5, locked=False) as w:
            w.insert(w.next_rev(), [("a", "p", "str:x", True)])
            raise RuntimeError("abort")
    assert s.top() == 0
    s.close()
    s.close()
    assert s.top() == 0 and s.index_names()


SUBJECT = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\U0010ffff"),
                  min_size=1, max_size=6)     # U+10FFFF: the strict xfail below


@settings(max_examples=60, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(subjects=st.lists(st.one_of(SUBJECT, st.builds(lambda a, b: f"{a}/{b}", SUBJECT, SUBJECT)),
                         min_size=1, max_size=8, unique=True),
       prefix=st.one_of(SUBJECT, st.just("a/"), st.just("é"), st.just("/")))
def test_a_prefix_query_matches_str_startswith(tmp_path_factory, subjects, prefix):
    s = SqliteStore(tmp_path_factory.mktemp("prefix"))
    with s.writer(5, locked=False) as w:
        w.insert(w.next_rev(), [(x, "p", "str:v", True) for x in subjects])
    want = [x for x in subjects if x.startswith(prefix)]
    assert [r[2] for r in s.rows(1, prefix=prefix)] == want
    assert s.subjects(1, prefix=prefix) == want
    s.close()


@pytest.mark.xfail(strict=True, reason="a prefix query's upper bound is prefix + U+10FFFF, exclusive, so a subject "
                                       "that is the prefix followed by U+10FFFF is left out")
def test_a_prefix_query_keeps_a_subject_after_the_last_code_point(tmp_path):
    s = SqliteStore(tmp_path / "s")
    subject = "a" + "\U0010ffff"
    with s.writer(5, locked=False) as w:
        w.insert(w.next_rev(), [(subject, "p", "str:v", True)])
    assert [r[2] for r in s.rows(1, prefix="a")] == [subject]
