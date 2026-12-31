:>> [DAT](DAT.md) → [how-to-recover](how-to-recover.md) 
# How to save a result whose ledger write failed
At the end a result you already computed is on the ledger, as it was sealed when it was made, without running it again.

Needs: the ledger's location, and either the process that holds the result or, for a dat, its folder.

A save is all or nothing: the value's bytes are pushed to the values store first, and its rows are committed only when every push has landed. A save that raised wrote no row, so it is always safe to repeat.

**The process is still alive.** The value is unchanged in memory. Restore access to the store, then make the same call again: `v.seal(L, name=...)`.

**The process has ended.** A dat sealed with `v.seal(keep=True)` before the save can be saved later by any process on the machine. The seal fixes its hash, inputs and time, and `keep=True` also copies its bytes into the kept folder (`$DAT_KEPT`, else `~/.cache/dvc-dat/kept`).

1. **Seal before you save**, in the program that makes the result:

    ```python
    # r1_run.py
    from pathlib import Path

    from dvc_dat import Dat
    from dvc_dat.ledger import Ledger

    L = Ledger("team", create=True)
    with L.transaction(by="human:me") as t:
        t.add("db", "db/values", Path("bucket").resolve().as_uri())

    folder = Path("long-run")
    folder.mkdir()
    (folder / "_spec_.yaml").write_text("epochs: 40\n")
    (folder / "model.txt").write_text("weights\n")
    d = Dat(folder)
    print("sealed here:", d.seal(keep=True)[:12])

    Path("bucket").write_text("")  # stands in for a store out of reach
    try:
        d.seal(L, name="model/long")
    except OSError as e:
        print("not saved:", type(e).__name__)
    print("ledger at revision", L.at().id)
    ```

    ```bash
    python r1_run.py
    ```

    ```text
    sealed here: a9a40b23ceef
    not saved: NotADirectoryError
    ledger at revision 1
    ```

2. **See what is waiting.** Each line is a value sealed here and never saved: its hash, when, its size, whether its bytes were kept, its folder.

    ```bash
    python -m dvc_dat.ledger.kept
    ```

    ```text
    a9a40b23ceef  2026-12-31T03:43:26Z           190  kept  …/long-run
    1 sealed and never saved (1 kept) in …/kept
    ```

3. **Save it.** `Dat.sealed_at_path` reopens the last seal of a folder:

    ```python
    # r2_save.py
    from pathlib import Path

    from dvc_dat import Dat
    from dvc_dat.ledger import Ledger

    Path("bucket").unlink()  # the store is back
    L = Ledger("team")
    d = Dat.sealed_at_path("long-run")
    d.seal(L, name="model/long")
    print("saved:", d, "at revision", L.at().id)
    ```

    ```bash
    python r2_save.py
    python -m dvc_dat.ledger.kept
    ```

    ```text
    saved: model/long at revision 2
    0 sealed and never saved (0 kept) in …/kept
    ```

Without `keep=True` the seal's record alone is stored, and the save reads the folder itself: it works while no byte of the folder has changed, and is `SealBroken` after. `python -m dvc_dat.ledger.kept purge older=14d` drops what you will never save. A value that is not a dat cannot be reopened by another process; make its result a dat when the run is long.

A function's result can be handled the same way: `seal=True` on the call runs it and seals it off the ledger, and `v.seal(L)` saves it later ([Running](api/ledger.md#running)).

## See also

- Task: [How to use a ledger](how-to-ledger.md) 
- API: [Value](api/ledger.md#value-interface), whose `seal` this page uses
- Reference: [Troubleshooting](troubleshooting.md) 
