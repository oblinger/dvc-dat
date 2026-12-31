# Changelog

Every user-visible change to `dvc_dat`, newest first.

## Versioning

[Semver](https://semver.org). A major marks a different DAT and is cut only by the owner, never by an agent: 1.x is the original DAT, 2.x is DAT with the ledger, 3.x is DAT with the `${…}` grammar on OmegaConf and Hydra's command line. A minor is a notable capability, one per run of related changes and cut by a release PR, not per feature PR. Everything else is a patch. `__version__` lives in `dvc_dat/__init__.py`.

## Unreleased

- **A sandboxed body under a root package that imports `numpy` can use it (fix).** The worker read the mounted root's `__version__` by importing it, then dropped every module that import added; the body's own import loaded `numpy` a second time in one process, where `arr.min()` returned or raised on `_NoValueType`, and any other C extension could break alike. The version is now read in a process forked for it alone, as the caller's side always did, so the worker loads each module once. What a run's `code` records is unchanged, so entries already written still hit. A sandboxed call that runs forks one more short-lived process.
- **A function in an untracked file no longer reads as clean code (fix).** The dirty flag asked git about tracked files alone, so a dat whose run function was never committed could stand `referenceable` at a commit that does not hold it. The file defining the function must now be tracked: untracked (ignored by git included), `dat.code.dirty` is true, the dat is capped at `sealed`, and a `dat.standing: referenceable` demand is refused before the run. On a ledger the modules the function's `code` records are asked about too: an unsandboxed call with one untracked is `NotEvaluated` naming it (`clean=True`: `NotClean`), its version reads `<commit 8>+dirty`, and a sandboxed run, which still runs, moves no `db/version` or `db/commit` clock. An untracked file that is not the function's code leaves the checkout clean, as before; so do one in `site-packages` and one marked `dat-noncode`. For a plain dat only the defining file is checked, not what it imports. Records already written keep their standing.
- **A pin that fails leaves no tag (fix).** With no git remote, `pin` made its `dat/<commit12>` tag before finding there was nowhere to push it, and a second `pin` took the tag as pushed and wrote `db/rerunnable`. The remote is now found first, and a push that is refused, times out or is interrupted removes the tag. A tag an earlier release left behind still reads as pushed: push it, or `git tag -d` it and pin again.
- **`target_exists: use` refuses a half-made dat (fix).** `use` returned any folder already there, so a dat whose run died (spec written, `run/` with no `dat.run_time`), one another process was still running, or a folder claimed with no spec yet (`FileNotFoundError`) came back as if finished. Such a dat is now `ValueError` naming its path and saying to delete it or replace it with `target_exists: overwrite`; nothing is run again. A finished run, and a dat created and never run (no `run/`), are returned as before. A dat that `run` makes with a `dat.do` holds an empty `run/` from before its spec is written, so a `use` in another process never takes it for finished between its create and its run's start (`dat.do` loading, `git` reading the code); a run that fails before it starts leaves it half-made too. A rerun empties `run/` in place rather than removing it, and a `run/` that is a symlink is `FileExistsError`, its target untouched. `Namespace._dat_from_template` now calls `DatManager._create(..., to_run=True)`, which passes `to_run` on to `_made`: a manager subclass overriding `_create` or `_made` without that keyword gets `TypeError`. The spec lands at a temp name and is renamed in, so a `use` never reads one half written. Docs: `spec-format.md` § `target_exists`.
- **With `USER` unset or empty, the writer is `human:unknown` (fix).** The just verbs (`python -m dvc_dat.ledger.recipes`) fell back to a fixed person's name, and a one-shot write through the head (`L.at().pin(v)`) to `human:user`; both now take `default_by()`: `human:$USER`, else `human:unknown`. Rows already written keep their `db/by`.
- **A hand seal records `platform/record` beside `platform`.** As a run's entry already does: the full platform record (card, driver, CUDA, torch, CPU) of the machine `v.seal()` ran on, when the environment has one; an environment that knows only its tag writes `platform` alone. The record enters the subject, so the same bytes sealed on two machines whose records differ are two subjects. Memo lookups are unchanged.
- **`DatManager.below(name)` and `DatManager.standing_of(name)`: the per-dat steps of a seal's trim and standing walk, overridable (additive).** `roots` reads each entry's own list through `below`, and the standing walk each input's standing through `standing_of`; behaviour is unchanged. A manager that holds a dat's record elsewhere (a folded assets ledger, say) overrides those two instead of copying `roots`.
- **A sealed blob never shares an inode with a working or materialised file (fix).** `put_path` hardlinked a sealed folder's files into the art store, and `get_to` hardlinked blobs into `art/dats/<name>/`, so an in-place write to either file (a rolling `Dat.save()` rewriting `_result_.yaml`, an editor saving a page) changed the blob under its name: two blobs of a resealed document were lost so. `store.place` now clones copy-on-write where the filesystem can (APFS `clonefile`, Linux reflink: no disk), else copies in blocks, mode and mtime carried over as stat'ed before the bytes are read; its `link=` and `clone_ok=` arguments are gone. A staged encoding is moved into place by rename (`ArtStore.put_staged`). On a filesystem with no clone (ext4) `seal(L, name=...)` writes each part twice (the blob, the view at the name), where it linked before. A load by name skips re-hashing a view file only when it stands as recorded at placement (inode, size, mtime, ctime, in `<art>/stamps/`), and re-places a view file that is its blob's own inode. New `ArtStore.mismatched()`: the blobs whose bytes no longer hash to their name. New `ArtStore.detach(dry_run=)`: every blob still hardlinked to another file (placed before this fix) gets an inode of its own, bytes, mode and mtime unchanged; run it once per store. A corrupt blob loaded into a fresh view is reported as corrupt, by path. Known and left: `DatManager.save_artifact(link=True)` still hardlinks (opt-in); outside `Kept`, a placed file is not flushed before its rename.
- **An absolute `path=` never deletes a folder holding files the store does not hold (fix).** A ledger run with an absolute `path=` (`x TARGET alias=/abs/dir`, an absolute or `${cwd:}` `dat.name`) replaced whatever folder was there. It is replaced now only when it is empty or its tree is one this store placed, names included: the files its stamp in `<art>/stamps/` records, each still holding the recorded bytes, or, for a folder placed by 3.2.0 or earlier (no stamp), the files of a value whose manifest the store holds, copies or hardlinks alike. A folder placed by this release is recognised even when some of its files are gone (deleted since, or a placement killed midway: the files are recorded before they are placed), and its leftover placement temp files are removed with it. A folder holding anything else (an edit to a placed file, a file under another name, a symlink, a folder with no placed file in it, empty ones included) is `FileExistsError`, naming the remedy (move the files away, or give the run another path); an absolute path that is itself a symlink is refused naming the symlink. A stamp only spares the re-hash of a file standing as recorded; it is never proof by itself. A `.DS_Store` or `__pycache__/*.pyc` beside a placed folder's files neither makes a same-hash run refuse nor rebuilds the folder.
- **A value's folder at its hash is checked on every load (fix).** `<art>/dats/<16 hex>/` was filled in when files were missing and otherwise trusted, so an edit or a stray file there was served as the sealed value. It is checked as a named view is (unchanged files by their recorded inode, size, mtime and ctime, others re-hashed) and rebuilt when it differs; a folder is stamped only when this load placed every file in it, or once each file is checked. A folder placed by 3.2.0 or earlier (no stamp) is re-hashed whole on its first load after the upgrade, then stamped; one whose files are hardlinks to the blobs (every such folder 3.2.0 placed), or that differs in any way, is rebuilt then, so anything written into it is removed. On a filesystem without clones (ext4) the rebuild copies each file, so the folder's disk use doubles where it shared the blobs' inodes. A folder is checked, placed and replaced by one process at a time (a lock file beside its stamp), so concurrent first loads wait for one another instead of failing; the lock is local to a machine. A write into that folder after a load is discarded at the next load: write a new folder and seal it.
- **A failed create's cleanup never masks its error, nor breaks another create (fix).** Two creates under one new parent, one failing: the failing one could raise `OSError: Directory not empty` from its cleanup instead of its own error, and the other could fail with `FileNotFoundError` (on macOS also `OSError [Errno 22]` or `FileExistsError`) when the shared parent was removed under it. The cleanup now leaves a folder that is not empty, and a create whose parent vanished settles again.
- **A load of an alias keeps a subdat being placed inside it (fix).** A dat's folder is placed spec first, so a load of `a` while `a/b` is mid-placement sees a subdat there instead of strays, and no longer deletes the files `a/b` placed so far.
- **Re-pointing a named view that is a symlink or a file leaves nothing aside (fix).** The link (or file) is removed, and a link's target is left as it was, subdats included: they were moved out of the target into the new view. The link itself was left as `<name>.old-<pid>-<id>` for good, one more per re-point.
- **`target_exists: overwrite` never deletes the root ledger (fix).** On a manager with a plain namespace, `dat.name: .ledgers/root` (or anything under a dat folder's `.ledgers/`, in any case on a case-insensitive disk: `.LEDGERS/root`) deleted the ledger's database and art store; it is `ValueError` before anything is removed.
- **`create` claims its folder (fix).** Two creators at once could settle on one folder under `${unique:}` or `target_exists: increment`, the second overwriting the first's spec and deleting its `run/`; under `error` the second succeeded. The folder is now made by an exclusive `mkdir` when the name is settled: the loser counts on, or raises `FileExistsError`; a name that is a dangling symlink raises `FileExistsError`. `DatManager._place` returns a folder that exists; an override that made the folder itself after calling `super()._place` should stop doing so. A create that fails, an override of `_place` that raises after `super()._place` included, removes the folder it claimed and the parent folders it made for it. A rival that claimed the name and dropped it again before the loser looked makes the loser settle again, not raise. A name ending in `/` where a file stands (`dat.name: r/`, `r` a file) is `FileExistsError`; it looped forever.
- **`sealed purge` spares a blob a concurrent `seal(keep=True)` reuses (fix).** A seal that found a part (or its manifest) held already wrote nothing, so the blob kept its old ctime and a purge in another process, before the seal's entry was written, deleted it: the new entry named bytes that were gone. A seal now touches each blob it reuses (its ctime is now; mtime and bytes unchanged), so the hour's grace covers it as one placed.
- **`sealed purge` passes over a file that vanishes as it looks (fix).** A concurrent `seal(keep=True)` renaming its temp file, or another purge, between the listing and the look at a file's age ended the purge with `FileNotFoundError`.
- **`sealed purge` ages an unnamed blob by when it was placed (fix).** The hour's grace read the blob's mtime, which a placed part inherits from its source, so a purge could collect the parts of a `seal(keep=True)` still writing its record. It reads the ctime now. A copy, a restore or a `chmod` of the kept folder restarts the hour.
- **`target_exists: overwrite` never deletes an artifact (fix).** A name reaching into the art folder (`../art/models/best`, an absolute path) deleted the artifact's folder and left the index pointing at it. Such a target, or one holding an artifact, is `ValueError` before anything is removed.
- **On a ledger, the command line's keys never bind `rev.run`'s options (fix).** `x TARGET clean=true` on a ledger function set the run's `clean` option instead of the function's key, and `path=`, `seal=` failed. Every `KEY=VALUE` is now the function's key (`kwargs=`). A dat run function named directly cannot take a key named `seal`, `clean` or `path` from the line (exit 1, `--dry-run` too): put it in a spec's `dat.kwargs`. The line no longer has a way to ask for `clean=True`.
- **`to_excel` and `dat_report` (fix).** `columns` trims a report with no `sheets` too. A report with `average`, `median`, `std` or `quantiles` writes its index, so the summary rows carry their labels (one more leading column). A `docs` key of one column names each file by its value. `show=True` opens the file without a shell.
- **A `Cube` over containers names each point's container (fix).** A point from a dat inside a container gets one more index column, `container`: the path name of the nearest container holding the dat. Points of `hello5/0` and `hello10/0` read `list` `0` alike and could not be told apart. A `Cube`, `from_dat` or `dat_report` over a container returns one more leading column; existing columns keep their names and values, and a cube over plain dats or one dat is unchanged. A point function's own `container` key is kept; the index is then renamed as any colliding index is (`container3`).
- **A `Cube` over nested containers adds each dat once (fix).** A dat inside a container inside the container was added once per enclosing container, skewing counts and averages.
- **`dat.run_time` counts hours past 24 (fix).** A 25-hour run read `01:00:05.000`; it reads `25:00:05.000`.
- **`move` and `delete` carry the dats inside the folder (fix).** Their index keys are dropped with the parent's, so a child's URN loads from its new place after a move and is gone after a delete; `move` drops keys only once the folder has moved.
- **`load_dat_config(path)` of a `.yaml`/`.yml` file that does not exist is `FileNotFoundError` (fix).** A mistyped config file loaded the nearest `.datconfig.yaml` above it, or defaults. A folder that does not exist yet still finds its world as before.
- **`ns.load` raises a missing dependency whose name is a prefix of the module (fix).** `torchvision.x` with `torch` missing read as "no such name" (and returned `default=`); it is `ModuleNotFoundError` naming `torch`.
- **`merge_dicts(a, b, c, inplace=True)` merges every dict into `a` (fix).**
- **`x --info` and the ledger lookup read the config file the world was built from, whatever its name (fix).**
- **Two kept behaviours stated where they are met (docs).** Bytes already stored keep the type of their first save, so a second name saved with no `type=` loads as that type, and a type given for bytes saved with none is `ValueError`. A run moves the whole process's working directory, so runs in several threads of one process are not supported; `Dependency capture` read as if they were.
- **A sealed dat's run refusal no longer suggests copying it; `Dat.copy` says a copy of a sealed dat is sealed (docs).**

## 3.2.0 — 2026-11-16

The ledger spill (#312 and #313), cut as a minor. Nothing to migrate: existing rows read as before, and a ledger with neither setting spills at the default.

- **A ledger spills a large value to the artifact store; two settings per ledger, `db/spill-threshold` and `db/max-fact` (additive).** A value whose encoded size is over the threshold (default 65536 bytes, floor 128) is stored in its row as `spill:<str|json>:<sha256>:<size>` and its bytes go to the art store by hash, pushed to the values URI with the transaction (`dvc_dat/ledger/spill.py`). A value over `db/max-fact` (default none) is refused with `FactTooLarge`, nothing written; a max at or below the threshold means the ledger never spills. A single get (`rev[s, p]`, `rev.get`, `v.preds[p]`) returns the real value; `all`, `history`, `select`, `rev[s]` and iterating preds return a `Spilled` (`tag`, `hash`, `size`, `load()`). **A query cannot filter on a spilled value except by whole-value equality**, matched by hash. `db/` rows are never spilled or refused; a copy re-judges each value against the destination's settings.
- **A value spilled inside a sandboxed function body reaches the values URI (#313; tests only).** A body's seal, a nested run under the same or another mount and a draft saved into a parent transaction each push the spilled bytes; a body's own transaction that would spill is refused with nothing written.

## 3.1.2 — 2026-11-15

`rev.reduce` and `@dat.reduce_fn` (#305 and #310), the fix to a nested sandboxed run's module credit (#306) and the memo-hit cost fix (#309), cut as a patch. Nothing to migrate.

- **`rev.reduce(name, over=[...], **keys)` and `@dat.reduce_fn`: a reduce over a set of values, incremental by merging the results of disjoint subsets already reduced (additive).** A reduce function is marked `@dat.reduce_fn` (`dvc_dat.dat`; `reproducible=` as on `@dat.fn`), `f(rev, *, accs, more, **keys) -> R`: `accs` are earlier results of `f` itself, same other keys, over pairwise-disjoint subsets of the ask, loaded (`[]` on a first step); `more` the inputs none of them covers, sorted, a `Value`/`Ref` loaded. It is the add-plus-merge shape of Spark's `aggregate` or Flink's `AggregateFunction` in one function, and its result may be any type. The decorator checks at definition that `accs` and `more` are keyword parameters and refuses `acc`; a `@dat.fn` taking `accs`, or `acc` beside `more`, is refused pointing to it; `rev.reduce` of anything else and `rev.run` of a reduce function are `TypeError`. Each step is one memo entry keyed by the sorted set, `db/keys` = `{"over": [...sorted], **keys}`, an input's identity its `ref:` or its canonical JSON, so the order never makes a second entry. An exact entry is a hit, nothing run; else among the function's entries with the same other keys whose `over` is a proper subset of the ask and that hold, greedily the largest (ties newest seal), then the largest disjoint from all picked, and so on, are `accs`, and the function runs once. A step carries `db/reduce/from` (the `accs` entries' subjects, a sorted JSON list, `[]` for none; a bare subject from an earlier build reads as a one-element list) and `db/reduce/more` (the inputs it added); each acc's dependencies join its trace. `fresh=True` reduces the whole set from scratch, the author's check of the law `f(accs=[f(A), f(B)], more=C) == f(accs=[], more=A | B | C)` by `same_as`. New `just reduce NAME over=A,B,C k=v`; `just why` prints a step's `reduced from:` (each acc) and `more:`. Docs: DAT Ledger § Reduce; demo-etl § Two reports merged.
- **A memo hit's cost no longer grows with the ledger; on Postgres it is ~22 round trips, not ~440 (fix).** `lookup` read two rows for every memo entry sharing the call's `db/keys`, whatever its function: 91 metrics keyed on one run's line-up made each hit read ~190 entries' rows, twice over (the line-up's own lookup), 444 Postgres round trips, 22 s through a Cloud SQL proxy at rev 100, growing with every entry. It now intersects the function's entries (`db/fn`, indexed) with the keys' first. A Postgres store answers a read at or below a revision it has seen committed (`top()` on its own connection) from a bounded in-process cache after its first round trip (`pgstore.CACHE_ENTRIES`, `CACHE_MAX_RESULT`): rows are only appended, a revision in one transaction, so such a read never changes; a read through an open write transaction is never kept. New `env.pinned()`: one memo lookup, and one `mnt.` name's resolution, discover the environment once (made again when a module was imported since), not nine times, each a few git calls. Measured on a Postgres ledger at rev 100 (91 metrics of one game): a hit 22 s / 444 SQL before, ~3 s / 22 SQL after. Nothing stored changes; nothing to migrate.
- **A sandboxed run nested in another body records only its own modules, not its caller's (fix).** The worker credited a package's first import with every module that import statement added, so `import comfort.report` in the caller credited `comfort` with `comfort/report.py`, and a nested run under the same mount importing `comfort.stages` was credited with `report.py` too: an edit to the caller's module reran every stage nested in it (demo-etl § Changing one stage's code ran 4/4/1 where 0/0/1 is right). A module is now credited with what was added after it and before the next module of its import chain. Entries already sealed keep their recorded modules and still hit while those files are unchanged; nothing to migrate.

## 3.1.1 — 2026-11-15

The Postgres object-index fix, cut as a patch; it also carries the URI-scheme backends and `--dry-run`'s spec, landed after 3.1.0 and held for this cut. Each Postgres ledger runs `python -m dvc_dat.ledger.pgstore migrate <uri>` once.

- **A Postgres ledger stores an object of any size: its indexes hold `md5(object)` (patch).** Postgres refuses a btree entry over 8191 bytes, and `quads_po (predicate, object, rev)` indexed every object, so a sandboxed call's code record (`db/modules`, ~20 KB) failed to commit on any Postgres ledger: `index row requires 19728 bytes, maximum size is 8191 (COPY quads)`. `quads_po` is now `(predicate, md5(object), rev)` and a `db/index` partial index `(md5(object), subject, rev)`; an object lookup reads `md5(object) = md5(%s) AND object = %s`, still an index probe. SQLite is unchanged. New `pgstore.migrate(uri)` and `python -m dvc_dat.ledger.pgstore migrate URI [URI ...]`: rebuilds a pre-3.1.1 ledger's object indexes in one transaction under the write lock, names kept, idempotent; needs the table's owner. Migration: run it once on each Postgres ledger; until then the ledger works as before, big objects still refused.
- **`x TARGET --dry-run` prints the resolved spec after the call.** When `TARGET` is a spec, each point's call line is followed by the spec that line would create, as YAML in the spec's key order: its `dat.base` chain merged, the line's overrides and fixed arguments applied, every `${…}` resolved (`expand_spec`; nothing written). Outside a ledger a `${unique:}` in `dat.name` shows as its first value (`exp`), the run counting it when it places the dat (`exp_4`); a ledger probes it. Through a ledger the same, for a dat spec; a function's dry run is the call alone, as before. A spec that does not resolve exits 1 with one line. A script reading `--dry-run`'s single line reads the first line.
- **Ledger backends are registered by URI scheme: `triples` and `values` (breaking, no version bump until the owner cuts one).** A ledger carries two URIs. Its location is the triples URI: a folder (also `sqlite://<folder>`) or `postgresql://…`, opened by the backend `register_triples(scheme, factory)` names, `factory(uri, create, overlay)` returning a `Store`. Where its bytes live beyond this machine is the values URI, the row `(db, db/values, <uri>)` in the ledger itself (`Ledger.values`; `Ledger.triples` the other), served by the backend `register_values(scheme, factory)` names, `factory(uri)` returning a `Values`: `has(hash)`, `pull(hash, path)`, `push(path, hash)`. Built in: `sqlite`, `postgresql`/`postgres`, and `file` (`file:///abs/folder`, bytes at `sha256/<2>/<hash>`, `backends.blob_path`). A scheme nothing registered is `LedgerError` listing what is. New config keys: `backends:`, dotted modules imported on a scheme miss so a fresh process has them, and `cache:`, the root under which a non-folder ledger caches its bytes (`<cache>/<ledger name>/art`; `DAT_CACHE` overrides; neither is `LedgerError`). A save pushes before it takes the write lock; a miss pulls from the values URI at the ledger's top. New module `dvc_dat.ledger.backends`. **Removed:** the `?art=<folder>` parameter of a Postgres ledger (now `LedgerError` naming the replacement); the earlier value stores whole: `register_store`, `Remote`, `dvc_dat.ledger.remote` (`blob_name`), the `(db, db/store, <name>)` row and each value's `db/store` row (rows already written are inert), `local`, `DAT_STORE_LOCAL`, the cloud metadata probe and `stores:` in the config (now `LedgerError`); `pgstore.is_dsn`. Migration: drop `?art=` from every Postgres location (config `root:`, registry `ledger/location` rows, `DAT_LEDGER`) and set `cache:` or `DAT_CACHE` to the folder whose `<name>/art` the old `art=` was; replace `register_store(name, f)` by `register_values(scheme, f)` in a module listed under `backends:`, and each ledger's `db/store` row by `(db, db/values, <uri>)` once its bytes are at that URI.

## 3.1.0 — 2026-11-10

The read guard, cut as a minor; it also carries `dat.defaults`' removal, landed hours after 3.0.0 and held for this cut.

- **A read guard on named ledgers (minor).** New `dvc_dat.ledger.register_read_guard(guard)`: `guard(name)` runs before `ledgers[name]`, `ledgers.<name>`, `dat.at` and `dat.load` open the ledger `name`, and refuses by raising; in a sandboxed body too, where it crosses by its import path and is imported at the first named open. One per process; `None` removes it; a guard its import path does not find is `TypeError`.
- **`dat.defaults` is gone; a spec's own `dat.kwargs` are its defaults (superseding an earlier decision; breaking, no version bump until the owner cuts one).** Two places for a default (`dat.kwargs` and `dat.defaults`, joined by `${oc.select:…}`) was one too many: the spec's `dat.kwargs` are the defaults, the keywords of `run`/`create` override them key by key, the stored spec holds the merged `dat.kwargs`, and a template reads `${dat.kwargs.x}`. A value a template reads that is not an argument of the function lives under any plain node (`params.tag`, read `${params.tag}`). A spec carrying `dat.defaults` is `ValueError` at create naming the change. **Removed:** `core.DAT_DEFAULTS`. Migration: move each `dat.defaults.x` to `dat.kwargs.x` (or a plain node), and `${oc.select:dat.kwargs.x,${dat.defaults.x}}` to `${dat.kwargs.x}`. Docs: README, concepts, expand, spec-format, DAT Class API, DAT Manager API.

## 3.0.0 — 2026-11-07

The changeover to OmegaConf inside, Hydra in front: the entries below, each with its migration.

- **The docs say the new grammar.** The API pages, `DAT Dat`, `DAT Ledger`, how-to, mount-commands and the README (the install tiers: `expand`, `hydra`, `tools`, `excel`) read `${…}`, the tiers and the command line's overrides; the demo notebooks are re-executed.
- **The command line speaks Hydra's override grammar (breaking).** `x TARGET [ARG ...] [OVERRIDE ...] [-m]` (`just run`): `KEY=VALUE` with today's `arg_value` on every install, an undotted key `dat.kwargs.KEY`, a dotted key a path from the spec's root; with the new extra `hydra = ["hydra-core>=1.3", "dvc-dat[expand]"]`, Hydra's `OverridesParser` reads `+k=v` (add), `++k=v`, `~k` (delete), choices `a,b` and sweeps `range(…)`, and `-m` runs one dat per point (on a ledger one `rev.run` per point, a point computed before a `hit`). Without the extra a word in that grammar is refused by name. An override's value is spec text: `${ns:asset.ocr}` resolves at create. **Removed:** `--set`, `--json`. Migration: `--set a.b=v` → `a.b=v`; a one-segment top-level key has no spelling yet.
- **Specs resolve on OmegaConf: the `${…}` grammar replaces `{…}` (breaking).** A spec's strings are resolved once at create by `OmegaConf.to_container(OmegaConf.create(spec, allow_objects), resolve=True)`, after `dat.base` is merged on plain dicts: `${batch}` a node of the spec (new: a value used twice is written once), `${ns:a.b}` a namespace name (`${ns:a.b, 1, x}` calls it), `${now:%Y}`, `${unique:}`, `${cwd:}` the built-ins, `\${` a literal `${`; a brace without `$` is text. New extra `expand = ["omegaconf>=2.3"]`; the base install expands `${unique:}` alone (same strings on every tier) and any other `${` is `ImportError` naming `dvc-dat[expand]`, before anything is written. A call-site keyword is data: escaped on `[expand]`, refused when it holds `${` on base. `dat.defaults` is a plain node (`${dat.defaults.x}`; kwargs over defaults is `${oc.select:…}`). A `dat.name` in the old grammar is `ValueError` naming its new spelling. New module `dvc_dat.expand` (`scan`, `unique_text`, `quote_spec`, `resolve_spec`, `expand_text`). `ns.expand(text, **vars)` keeps its signature, its keywords the top-level nodes; `ns.expand_spec(spec)` takes no keywords. A whole-segment `${unique:}` in a `dat.name` counts `1`, `2`, `3` (it was a suffix there). **Removed:** the `{…}` grammar, `spec_variables`, `expand_spec(**vars)`. Migration: rewrite each reference (doc/expand.md has the table); a memo entry whose spec has `dat.preds` re-keys once.
- **The ledger loads without the Dat layer.** `import dvc_dat.ledger` (and `import dvc_dat`) imports no `dvc_dat.core` and no `dvc_dat.do`; `Dat`, `DatContainer`, `DatManager` and `Namespace` load on first use of the name (PEP 562). `dvc_dat.core` registers `Dat` with the new `dvc_dat.ledger.hooks` (`register_dat_layer`, `dat_class`, `is_dat`, `manager`) when it is imported, and a stored dat read back by its class name imports it. `Namespace` moved from `dvc_dat.do` to `dvc_dat.namespace`; the `{}` expander from `dvc_dat.core` to `dvc_dat.expand`; the dat branch of a sandboxed run to `dvc_dat.datrun`; `CODE_PATHSPEC` to `dvc_dat.ledger.env`; the dotted `get`/`set` walk to `dvc_dat.ledger.codec`. **Removed:** `dvc_dat.ledger.Dat` (write `from dvc_dat import Dat`). Migration: that import.
- **pandas is out of the base install.** `pip install dvc-dat` pulls pyyaml alone; the tables (`dt.from_dat`, `dt.to_excel`, `Cube`) need the new `tools` extra (`dvc-dat[tools]`), and without pandas they are `ImportError` naming it; `excel` now brings `tools`. `dt.list` and `x --list` need no pandas. Migration: a project using the tables installs `dvc-dat[tools]`.

## 2.68.1 — 2026-11-07

- **A seal's writes are durable: flushed before the rename (patch).** Every seal record, kept blob and kept part is written at a temp name, flushed (`F_FULLFSYNC` on macOS, where `fsync` leaves the bytes in the drive's cache; `fsync` elsewhere, and on a filesystem that refuses `F_FULLFSYNC`), renamed into place, and its folder flushed. A kept folder (`$DAT_KEPT`) on a removable drive pulled right after a seal holds the record whole or not at all. `place(..., durable=True)` and `FileSink(..., durable=True)` carry it; both default to `False`, so the ledger's art store is unchanged. Migration: none.

## 2.68.0 — 2026-11-06

- **`Video` stores what it is given and converts only on request (minor).** A seal copies any codec in any container, video and every audio stream, split at keyframes near every 10 s, on every ledger; only frames in memory are encoded. New `Video.convert(codec, pix_fmt=None, fps=None, audio="copy", options=())`: any format `ffmpeg` can encode, no list, returning a new unsealed `Video`. `clip` keeps the audio. A stream MP4 cannot hold is stored in Matroska segments (`seg/00000.mkv`), and `path()` then gives a `.mkv`. Removed: the `ledger/video` row, `seal(canonical=)`, `Standard`, `STANDARD`, `DEFAULT_STANDARD`, the warning, and `standard` in the manifest; `audio` joins it. A video sealed before this has no audio and keeps its hash; sealed again, it gets a new one.
- **Fix: joined segments of a source with B-frames ran long.** Every fragmented segment's video started late by the B-frame delay, so `path()` was longer than its source and a re-encode of it gained frames. Segments are written with `delay_moov`, so `path()` matches its source's timing.

## 2.67.0 — 2026-11-06

- **`Video`, a video as a ledger value (minor).** `dvc_dat.ledger.Video` holds a source, a URL (`Video.from_url`, through `fsspec`: the new `video` extra), a local file (`Video.from_path`) or frames in memory (`Video.from_frames(frames, fps)`), and stores it as a folder of fragmented-MP4 segments plus `manifest.json`, encoded as a `Dat`'s content manifest, so a shared segment is stored once. Sealing converts through one `ffmpeg` process, never holding the video whole: to the standard the root ledger declares for the ledger, `(ledger/<name>, ledger/video, "h264 yuv420p cfr seg=10s")`, transcoding unless the source already is in it; `seal(canonical=False)` or a ledger with no row (warned once) keeps the source codec and splits at keyframes. A load reads the manifest alone; `frame(n)` fetches one segment, `frames(a, b)`, `iter()` and `clip(a, b)` the segments they cover, `path()` joins them into one MP4 once. `ffmpeg` and `ffprobe` are required to seal or read one. The encoding rule holds on the stored form; a source's conversion is its stated limit (an `xfail(strict=True)`). Docs: DAT Ledger § Video Interface.

## 2.66.1 — 2026-11-06

- **Fix: a read on a pool thread is recorded on the run that handed it the work.** 2.65.1 marked a thread started inside a run and let only marked threads read for an open run, so work a body submitted to a `ThreadPoolExecutor` whose thread was started before the run was recorded on no run (its `foreign:` items were missing), and a pool thread first started inside one run kept reading for it when a thread outside every run handed it work while that run was open. The run now travels with the work: `ThreadPoolExecutor.submit` runs each item with the submitter's run, or none, and a thread started inside a run runs with that run; a thread that outlives its run reads for none. The process-wide list of open runs is gone. Reads through the recording `Rev` were never affected, so no memo hit was stale: `foreign:` items are provenance and are in no hit test.
## 2.66.0 — 2026-11-06

- **`copy` follows the subdats, with `skip` (minor).** `t.copy(*values, ..., skip=None)` copies each value's subdats (its `db/subdat/` rows) with it, and theirs in turn, in the same revision, whatever `deep` says. `skip` takes relative-path suffixes as `seal(skip=)` does: `None` is `("run",)`, `()` follows every subdat, any other list adds to `("run",)`; a bare `str` is `TypeError`. A skipped subdat is not copied, and the copied parent's row for it is the global reference `str:<ledger>@<rev>:<child subject>` to the original, which `dat.load` reads. `safe` judges each child as any value the copy brings; the parent's hash and subject do not move. **Changed:** a copy without `deep` used to write the parent's `ref:` row with the child absent from the destination, and `deep=True` brought `run/` too; now the child comes without `deep`, and `run/` stays behind unless `skip=()`. Docs: DAT Ledger § Copying, § Subdats.

## 2.65.1 — 2026-11-06

- **Fix: a thread started outside every run no longer reads for another thread's run.** The `foreign:` hook gave a read in a thread with no run of its own to the latest open run, any thread's. Two threads racing for one memo entry each recorded the other's `eval:` as a `foreign:` item, so the two entries' traces, and subjects, differed. `Thread.start` now marks a thread started inside a run; only such a thread reads for an open run that is not its own. A thread a body starts is unchanged.

## 2.65.0 — 2026-11-06

- **`safe` reads a ledger's lifetime on the root ledger (minor).** `lifetime_of` reads `(ledger/<name>, ledger/lifetime, permanent|archival|transient)` on `ledgers.root` at its head, the registry's row, instead of on the ledger itself, so a ledger that is gone or offline is still judged. A row a ledger writes about itself is no longer read. `t.copy(..., safe=True)` is `NotCopied`, nothing written, when root does not open, or declares no lifetime, more than one, or another word for a ledger it must read. `safe=False` reads nothing, as before. Docs: DAT Ledger § Copying, § Many ledgers, the row table.

## 2.64.0 — 2026-11-06

- **`Value.Table` encodes its columns, not how they were held (minor).** `encode` drops schema metadata (the table's and each top-level field's, pandas' included), combines chunks, names every parquet writer option, and writes the footer's `created_by` as `dvc-dat Value.Table` in place of `parquet-cpp-arrow version <x>`. Equal tables now give the same bytes whatever their chunking, pandas or arrow origin, metadata, or pyarrow version (25.0.1 and 26.0.0 measured identical), and a table over 131072 rows re-encodes the same after a read. A decoded table carries no metadata: a `DataFrame`'s pandas metadata is not restored. **Stored hashes of every `Value.Table` move**: an old lookup misses and recomputes; nothing wrong is returned.
- **`Value.Blob` encodes plain data canonically.** Within exact `dict`, `list`, `tuple`, `set` and `frozenset`, dict items and set members are written in an order chosen from their values (by value when every key is one of `str`, `bytes`, `int`, non-NaN `float`; else by the pickle of each), and no `str`, `bytes` or plain container is written as a pickle back-reference, so equal plain data gives the same bytes in any process and under any `PYTHONHASHSEED`, and a decoded set re-encodes the same. Not canonical, and stated as `xfail(strict=True)` limits: any other object (a class instance, a `dict` subclass, a numpy array) pickles as pickle writes it, and plain data that contains itself is pickled as given. A decoded dict iterates in the canonical order, not its insertion order. **Stored hashes of a `Value.Blob` holding a dict, a set, or a repeated string, bytes or container move**: an old lookup misses and recomputes; nothing wrong is returned.

## 2.63.0 — 2026-11-05

- **Root, the one list (minor; removes keys, no shim).** `.datconfig.yaml` is the one config file, committed: `root:` (a folder relative to the file, or a DSN) names the root ledger, whose registry (`ledger/<name> ledger/location <where>`, a name holding `ledger/dropped` gone) lists every other ledger; without `root:` the root is a SQLite folder `.ledgers/root` under the first dat folder, made on first use, and nothing reads root before a name is asked. **Removed:** the `ledger:` and `ledgers:` keys and `.datconfig.override.yaml`; each is refused naming its replacement (`ledger: X` is `root: X`, `default: root` and `namespace: ledger`). `DAT_LEDGER` (a registered name, or a location) wins over a committed `default:` (likewise); neither is a one-line `LedgerError`. `namespace: ledger` is the only namespace switch. `ledgers` is a mutable mapping filled lazily from the registry, one read of root per project and process: `ledgers[name]`, `ledgers.<name>`, `in`, iteration (`root` first), `len`; `del ledgers[name]` drops a name for this process (a handle in hand keeps working); `ledgers[name] = Ledger(...)` puts one in by hand, and `ledgers["root"] = ...` before the first name is a temp root. An unknown name is `KeyError` naming the registry. A sandboxed body gets the caller's view, `del` included; a caller that never read root ships its location and the body reads the registry there. `Ledger(create=True)` writes `default: root` and `namespace: ledger` and makes the root. `stores:` is a known config key now that the override file is gone (`DAT_STORE_LOCAL` stays the per-machine choice). Docs: DAT Ledger § Many ledgers, DAT Dat § Configuration, the demos.
- **A `Dat`'s spec is written with its keys sorted.** `create` dumped `_spec_.yaml` in the spec's key order, so equal specs in another order gave other bytes. **Stored hashes of a `Dat` whose spec was not in sorted order move**: an old lookup misses and recomputes; nothing wrong is returned.
- **`Code.decode`.** A `Code` decodes to one with the same identity (`modules` and the mounts hash), so encode, decode, encode gives the same bytes. The description (version, commit, lock, mounts) is not in the bytes and not the identity: loaded by its name `<unit>@<version>`, the unit and version come back; the rest is `None` or empty. `Code`'s encoding is unchanged: no stored hash moves.

## 2.62.0 — 2026-11-05

- **A value's encoding is deterministic and lossless.** The rule is on `Value` and in [DAT Ledger](doc/DAT%20Modules/ledger/DAT%20Ledger.md) § Value Interface, and `tests/ledger/test_value_encoding.py` measures `Value.Blob`, `Value.Table`, `Dat` and `Code` against it; what each breaks today is `xfail(strict=True)`. Docs and tests: no encoding changed.
- **A sandboxed body reads other registered ledgers (minor).** `ledgers.<name>`, `dat.at("<name>@<rev>")` and `dat.load("<name>@<rev>:<value>")` work in a sandboxed function, SQLite and Postgres, over the caller's `ledgers:` section, which crosses to the worker with the call. The handle is read-only (`Ledger.read_only`): `Transaction` refuses it, its connections are read-only, and `rev.run` on it is a lookup, a miss `ConfinedWrite`. Each value or run read is a `foreign:` item with its `<ledger>@<rev>`; a raw row is untracked; a memo hit is unchanged. A `Dat` read so is rebuilt in the child, nothing placed on that ledger (`ReadOnlyArt`, `ArtStore.dats`). A `Ref` or sealed `Value` key on another ledger now works in the worker: it crosses with its location and revision. An unsaved `Value` stays refused as a key. `Ledger(<location>)` in a body stays `ConfinedWrite`.
- **`rev.last_rev(*pattern, default=None, since=None)`.** The `Rev` of the last row matching a pattern at or before `rev`, removes included: `history(*pattern)[-1].rev` without decoding. `L.at(412).last_rev("game/G1").id`.
- **Fix: fetching a value's bytes from its store inside a sandboxed body.** The fetch's own folder and temp file went through the write hook; the whole fetch is now the ledger's machinery.
- **The Rerunning tutorial.** `demo-rerunning`: a past revision read, today's code over it, a sweep through `L.revs`, what a sweep recomputes, and a value rerun from its pinned commit. Docs only.

## 2.61.0 — 2026-11-05

- **A dat seals the subdats under it, and its hash excludes them (minor).** A dat inside a dat's folder tree (`is_subdat_dir`, one predicate for `_walk` and `_hash_dat`) is out of the parent's manifest and `dat.sha256`; a save seals it with the parent, in one transaction, children recursively, as a value named `<parent>/<relpath>` depending on the parent, and writes `(<parent>, db/subdat/<relpath>, ref:…)`. A child is reached by that alias alone; a loaded parent exposes nothing. **The hash of a `Dat` holding `run/` moves** (its manifest loses `run/*`). A loaded dat no longer has `run/` placed: load `<name>/run`.
- **`seal(skip=)` and `skip_subdats`.** Relative-path suffixes to decline, the argument on top of the class default, `skip=()` nothing: a declined subdat stores no byte and its row says `str:declined`. `Dat` declines nothing.
- **Setting `name` moves the alias tree.** Every alias with prefix `<old>/`, in the same transaction. `t.copy(deep=True)` brings the subdats; `t.add` takes a sealed value on a `db/subdat/` row. A dat inside the running dat's folder enters no `dat.dependencies`.

## 2.60.0 — 2026-11-05

- **Present code over past revisions: `L.revs` and `v.at` (minor).** `L.at(rev).run(target, **keys)` already ran the checkout's code over a revision's rows; two things were missing. `L.revs(which, *, since=None, until=None) -> Dict[str, Rev]` names a set of past revisions by label and reads the ledger only: `"release"` (each `db db/version` add, labelled by the version), `"tag"` (each `db db/tag` add), `"day"` / `"week"` / `"month"` (each period start in the span, labelled `2026-11-02`, `2026-W45`, `2026-11`, the latest revision stamped at or before it in the display zone; a period before the first stamp is omitted), or an iterable of `at` arguments, labelled by `str(each)`; `since` and `until` are `at` arguments or a month `2026-11`. The sweep is `{label: rev.run(...) for label, rev in L.revs(...).items()}`. Every run's result carries the row `(<value>, db/at, "<rev.id>")`, the revision it read, written beside `db/fn` and read back as `v.at` beside `v.rev`, the revision that saved it (`None` for a hand seal). `RunTrace.at` carries it, so a draft or a locally sealed result saved later writes it, and it crosses the sandbox worker's pipe. Provenance only: outside the subject's hash and the hit test, so no key moves, and an ask at 413 may hand back the entry computed at 412, its `db/at` still 412. A value sealed before this has no row. `t.copy` leaves `db/at` behind (it names a revision of the origin); a copy's `v.at` is `None`.
- **Fix: `rev.rerun` reads the revision the run read.** It read the revision that saved the value, so a value run at a past revision was compared against rows it never saw. It now reads `db/at`, the saving revision when a value has no row. Docs: `DAT Ledger` (`revs`, `Value.at`, § Running over past revisions, the `db/` rows, § Rerunnability, § Copying).

## 2.59.0 — 2026-11-05

- **A `.devN` version is a version (minor).** `db/version` takes `MAJOR.MINOR.PATCH[.devN]` on every subject but `db`, whose release stays `MAJOR.MINOR.PATCH`. A clean run of code at `1.3.6.dev2` moves `db/repo/<repo>/<package>` and `db/repo/<repo> db/commit`, which it skipped before, so its commit can be pinned; the clock orders by PEP 440, `1.3.5 < 1.3.6.dev1 < 1.3.6.dev2 < 1.3.6`. `bump` and `bump_source` still step plain versions only. Docs: `DAT Ledger`.

## 2.58.0 — 2026-11-05

- **The site's vault plugin ships in the package (minor).** `dvc_dat.docs.vault`, the MkDocs plugin `dat-vault` on the `mkdocs.plugins` entry point: Obsidian vault pages rendered for a site (wiki links, breadcrumbs, identity rows, separators, block ids, heading fragments, links out of `docs_dir`), and `<!-- methods: pkg.Class -->`, a table of a class's public members whose every row links to its API anchor and reads its docstring's first line. Read with griffe, importing nothing; `mkdocs` is imported only by the plugin, so a library user needs no new dependency. Options `packages`, `api_dir`, `repo_blob`.
- **One site, four tabs.** Tutorials, How-to, Architecture, API Reference, with `doc/tutorials.md` and `doc/how-to.md`; the nine notebooks render as pages (mkdocs-jupyter, never executed by the build); `just docs` builds `--strict`. `.github/workflows/docs.yml` deploys every push to `main` to https://oblinger.github.io/dvc-dat/. `tests/test_docs_site.py` checks the plugin and, after a build, the site.
- **`just demo` generates every notebook from its script.** `build_notebook.py` now runs over all eight it did not cover, so a re-run churns no cell id; edit the `.py`, never the `.ipynb`.
- **Module pages' class tables are generated.** `DAT Dat` and `DAT Ledger` carry `methods:` directives; the public attributes that had none have docstrings. What the package exports moved from `overview.md` to `api/index.md`.

## 2.57.0 — 2026-11-05

- **`dat.at` and `dat.load`: the global reference resolves (minor).** `ledger.at(rev)` stays that ledger's alone; across ledgers the verbs are module-level. `dat.at("<ledger>@<rev>")` is the plain `Rev` on any registered ledger (or one open in this process). `dat.load("<ledger>@<rev>:<name-or-sha>")` is the value: `sha256:<hex>` finds it by the hash of its bytes in that ledger's `db/value` rows, `KeyError` when none. Both take an optional default ledger (a `Ledger` or a name; else the active one) for a bare reference: a bare revision for `at`, a bare `<name-or-sha>`, read at the head, for `load`. In a project with no ledger, `dat.load(name)` is `Dat.manager.load(name)`. Docs: `DAT Ledger` § Many ledgers.

## 2.56.0 — 2026-11-05

- **`t.copy`: a value moved onto another ledger with the same hash (minor).** `Transaction.copy(*values, deep=False, safe=True, rerunnable=False)`, `L.at().copy(v)` the head form (`Head.ONE_SHOT`; no `L.copy`). A value is a sealed `Value` (read at its ledger's head) or a `Ref` (at its revision). The bytes go to the destination's store if absent, by hash, never decoded (`Value._stored_hashes`; a class with `_parts` says where they are recorded), uploaded to its value store when it names one; the subject rows, `db/code/<16 hex>`, the preds' declarations, a sandboxed function's mount when the prefix is free, the value's name and `(<value>, db/copied-from, <ledger>@<rev>)`; the run's commit as `(<value>, db/commit, <sha>)`, since one revision's clock cannot hold the commits of a chain (`run_of` reads it first). `db/store`, `db/rerunnable`, `db/rerun` stay behind. `deep`: the inputs, recursively, whatever their ledgers. `safe`: reads `(ledger/<name>, ledger/lifetime, permanent|archival|transient)` on each ledger: an input ranked below the destination is copied by the same rule, one at or above is referenced, `NotCopied` when a lifetime is undeclared or an input cannot be found; a source's `db/rerunnable` is asserted again. `rerunnable`: the claim asserted here, as `pin`. Inputs are value keys, values the trace read and `foreign:` items (2.55). Refused with `NotCopied`, nothing written.
- **Only the spec.** Under `safe` (and not `deep`), a value whose first unconditional clause reaches `True` or better, whose commit is pinned and whose every input is safe in turn (on a permanent ledger, or by this rule) keeps its rows and not its bytes: `(<value>, db/spec-only, true)`, its commit's `db/pinned` row. A load is `SpecOnly`, a memo lookup passes it over, a run or a byte copy fills it. `rev.rerun` of a copied value runs at its origin while that ledger can be found, else on the copy.
- **`@dat.fn(reproducible=...)` replaces `deterministic=`.** `"exact" | True | None | False`, a tuple of a level and the predicates that must match, or a list of those, first match wins. Default `None`. The claim is a row at seal, `(<value>, db/reproducible, [[level, [pred, ...]], ...])`, beside `db/fn`, outside the subject's hash; `None` writes none. `rev.rerun` reads it from the ledger, compares the listed predicates, takes the first clause that matches: `reproduced` on equal hashes, else `exact` is `differed-deterministic` (the one error), `True` is the new `differed-as-allowed`, `None` and `False` are `differed-nondeterministic`. Mapping: `deterministic=True` is `reproducible="exact"`, memo widening kept (any clause reaching `exact`); `False` is `False`; `None` is `None`. **Breaks, no shim:** `deterministic=` (`TypeError`), `Fn.deterministic`, `FnMark.deterministic`, `Rerun.deterministic` (`reproducible`, the level judged), `policy.DETERMINISTIC` (`EXACT_FIELDS`). A value sealed before this has no row: a rerun reads it as unknown. A mounted function's claim is a literal; a computed one is `TypeError` at load (it read as `None`).
- **`pin` refuses a `foreign:` input it cannot find.** Docs: `DAT Ledger` (`copy`, `Fn.reproducible`, `NotCopied`, `SpecOnly`, § Reproducibility, § Copying, the `db/` rows, `Rerun`, `dat.fn`).

## 2.55.0 — 2026-11-05

- **A dat's run function sees the revision it was run against (minor).** `dat.run_rev`, the string `<ledger>@<rev>` (the ledger's store name), is written in the run sub-dat's results beside `dat.run_at` before the function starts, so it is outside `dat.sha256`. `dat.at` is the `Rev` it names: the recording `Rev` during the run, a plain one afterwards; a runtime attribute, never in `_spec_.yaml`, not pickled; `ValueError` for a dat not run on a ledger. Inside a run a plain `Dat.manager.run` is run against the same revision.
- **Fix: an unsandboxed dat run reads names at its pinned revision.** While a run is open the manager's `LedgerNamespace` (a config's, or the run's ledger's) resolves at the run's revision, as the sandbox worker's does; it read the head while `alias_reads` recorded the pinned revision, so an entry claimed a revision its body did not read. `alias_reads` tests each name at the pinned revision too. No key moves; a run at the head is unchanged.
- **Every value and run a run reaches is recorded, on any ledger.** A process-wide hook sees each `load`, `value`, `values` and `run` through a `Rev` that records nothing and adds the dependency item `foreign:{"at":"<ledger>@<rev>","name":<name>}` -> `ref:<class>:<hash>`. Provenance only: a `foreign:` item always holds, so a name moving on another ledger is no miss, and `value.matches` and the memo ignore it. The recording `Rev` is unchanged; raw rows on other ledgers are not tracked; nested runs each see their own reads; a thread a body starts reads for the latest open run; a child process is not seen. A value key on the run's own ledger loaded through its `Ref` adds nothing. An entry that read this way gets a new subject (the trace is in it); an entry that did not is unchanged. A sandboxed function reaches no other SQLite ledger (`ConfinedWrite` at its open), and a `Ref` key on another ledger is `TypeError` in the worker; on Postgres its connection to the same server passes the network hook, the art store read does not. Docs: `DAT Ledger` (`Dat.at`, § The dependencies), `DAT Dat`, `DAT Class API`, `concepts`, `overview`. **Internal:** `Ref._load` is `load` unrecorded; `ledger.opened`, `named.ledger_named`, `named.rev_named` resolve a `<ledger>@<rev>`.

## 2.54.0 — 2026-11-04

- **Rerunnability: a value's commit is tagged and pushed so its run can be rerun (minor).** `t.pin(value, recursive=False, rerun=False)` tags the commit the value's run names, `dat/<commit12>`, in the repo's checkout, pushes the tag to its remote and returns only after the push, then writes `(db/repo/<repo>/<commit12>, db/pinned, dat/<commit12>)` (once per commit per ledger; a pinned commit pays no push) and `(<value>, db/rerunnable, true|recursive)`, the value's claim: its commit pinned, its function a top-level `@dat.fn` of its module at that commit, every input on the ledger (`recursive`: every input that is a run's result claims the same, down to values with no run). `NotPinned` (nothing written, no tag pushed) for a hand seal, a revision naming no commit, a commit unknown here or not holding the bytes the run loaded (a sandboxed run from a dirty checkout), a closure, an input on no ledger, or a refused push. `rev.rerun(value)` checks the pinned commit out under `<ledger>/rerun/<commit12>/<repo>` (a worktree, or a depth-1 clone of the tag when the checkout lacks the commit), syncs its `uv.lock` when it has one, runs the function there in a fresh interpreter (`python -m dvc_dat.ledger.pin`; sandboxed functions in its worker) over the recorded keys and compares the hash: a `Rerun` whose outcome is `reproduced`, `differed-nondeterministic` or `differed-deterministic`; `pin(rerun=True)` records it as `(<value>, db/rerun, <outcome>)`, the last being `Differed`. `L.at()` with no argument is now a `Head`, a `Rev` that is also a transaction: `L.at().pin(v)` opens a transaction, pins and commits (`by=`, `human:<user>` by default). Recipes `just pin VALUE [recursive=true] [rerun=true]` and `just rerun VALUE`. Tests on a bare remote (`tests/ledger/test_pin.py`): the tag pushed before `pin` returns, one push per commit, a refused push writes nothing, a fresh clone reruns after the branch is squash-merged, deleted and collected.
- **The decorators live under one name, `dat`.** `from dvc_dat import dat`: `@dat.fn`, `@dat.warm`, `@dat.command` (`dvc_dat.just.command`, unchanged). **Breaks, no shim:** `ledger_fn` is gone from `dvc_dat.ledger`; `@ledger_fn` → `@dat.fn`, and a mounted function is recognised by `@dat.fn` (`dat` as any name `from dvc_dat import dat` binds, or `@dvc_dat.dat.fn`), no longer by `@ledger_fn`. Every demo, notebook and test is renamed.
- **`@dat.fn(deterministic=True|False|None)`: the claim is the function's, not the call's.** `Fn.deterministic` (read off the object installed, off the source mounted) replaces the call-time keyword: a `True` function's every memo lookup asks for the same card and driver on top of the memo policy, and its rerun that differs is `differed-deterministic`; `False` says a rerun may differ; `None` claims nothing. **Breaks, no shim:** `deterministic=` is gone from `Fn.__call__`, `rev.run` and `RESERVED_KEYS` (passed, it is a key the function does not take: `TypeError`).
- **`@dat.warm`: a process-level memo for boot computations the author promises not to mutate.** Keyed by the canonical hash of the arguments (a sealed `Value` by hash, a `Ref` by subject, a `Rev`, a `Ledger`, plain data by `canonical()`; anything else `TypeError`), one bounded LRU per process by estimated bytes (`DAT_WARM_BYTES`, 2 GiB), `dat.warm.clear()` and `dat.warm.stats()`. Invisible to the ledger. Docs: `DAT Ledger` (`pin`, `rerun`, `Head`, `Fn.deterministic`, § Rerunnability, § dvc_dat.dat, the `db/` rows), `cli.md`, `api/ledger.md`.

## 2.53.0 — 2026-11-04

- **Values stream to and from the store, never whole in RAM (minor).** `Value.encode(self, out)` writes the value's bytes to a binary write stream the store opens and returns nothing; `Value.decode(cls, src, store)` reads them from a binary read stream (`ArtStore.open(h)`, a real file). The stream a value encodes into is a sink: write-only, forward-only (`seek` is `io.UnsupportedOperation`), hashing and counting as it goes (`codec.hash_sink()` keeps nothing; `ArtStore.sink()` and `Kept.sink()` write a temp file renamed to its hash at close). `Value.Blob` pickles into the stream, `Value.Table` writes parquet into it, `Code` and `Dat` write their identity and manifest; a `Dat`'s files still stream in as parts. A save encodes once (was four times for `seal(L)`): into a staged file in the art folder whose hash is the value's, uploaded by path to a value store and hardlinked into place at commit; `v.seal()` then `v.seal(L)` encodes twice (was three). No existing hash moves (`Blob`, `Table` and `Dat` hashes pinned as 2.52.0 literals in `tests/ledger/test_stream_values.py`); `Remote` and `register_store` are unchanged. Docs: `DAT Ledger` (`encode`, `decode`, `Dat.decode`, the art store), demo notebooks re-executed. **Breaks, no shim:** every `Value` subclass's `encode()` / `decode(data, store)` becomes `encode(out)` / `decode(src, store)`; `ArtStore.get` and `ArtStore.put` are gone (`open`, `sink`); `Dat._materialise(h, files, store, name)` takes the hash and the parsed manifest (`Dat._stored_manifest(store, h)` reads one); `Value._seal_bytes` takes the encoding's size; `Kept.seal(record, keep, parts)` takes a flag, the encoding written first through `Kept.sink()`.
- **The API walkthrough shows a run step by step.** Docs only: the 3-step create is now the seven steps of a run (load the spec, apply keywords, expand, memo key, create, run, seal), with one expansion cell showing a keyword; the table example is `timestables` (`specs.times12`, its folder named `times{n}`); a base-case pipeline runs on one game (`game="G1"`). `api-walkthrough.ipynb` is generated from its `.py` by `just walkthrough` (`build_notebook.py`), with cell ids that a re-run leaves alone, and the test suite now runs it.

## 2.52.0 — 2026-11-03

- **A ledger names its value store, `db/store`; consumers register stores (minor).** `register_store(name, factory)` and the `Remote` protocol (`exists(h)`, `put_path(path, h)`, `get_to(h, dest)`, by sha256 hex) are the public extension point for remote byte stores; dvc-dat ships no cloud code. The row `(db, db/store, <name>)` names a ledger's store, `local` when absent; `local` resolves per process (`DAT_STORE_LOCAL`, then a 0.3 s cloud metadata probe when that cloud is registered, then `stores: {local: ...}` in `.datconfig.yaml`/its override, then `folder`, the ledger's art folder alone). A seal uploads its value's parts and encoding before the write lock and writes `(<subject>, db/store, <name>)`; a read that misses the local folder fetches from the store the value's row names, checked against the hash. Remote layout convention `ledgers/<ledger>/sha256/<2>/<hash>` (`remote.blob_name`). A ledger with no store registered behaves exactly as 2.51.0. Docs: `DAT Ledger` (`register_store`, `Remote`, `db/store`, § Value stores), `api/ledger.md`.

## 2.51.0 — 2026-11-03

- **"Fenced" code is "sandboxed" again, "resident" code is "unsandboxed" again (reversing 2.46.0; minor).** A rename, behavior unchanged. The module `dvc_dat.ledger.fence` is `dvc_dat.ledger.sandbox` (`run_sandboxed`, `load_sandboxed`, `sandbox_code_at`), `Code.fenced` is `Code.sandboxed`, the provenance `eval:fenced` is `eval:sandbox` and `eval:resident` is `eval:unsandboxed`; error messages, docstrings, docs, figures and the demo notebooks (re-executed) say the old words. No aliases. **Breaks:** the import path, `Code.fenced`, and the two provenance strings a `where={"db/provenance": ...}` query names; rows written by 2.46.0–2.50.0 keep `eval:fenced` / `eval:resident`.

## 2.50.0 — 2026-11-02

- **Keywords fill a spec: `dat.defaults` and `dat.preds`; `run` and `create` both take keywords; a `Dat` is no run target (minor).** `Dat.manager.run(spec, **kw)` creates and runs; `Dat.create(spec, *, path=None, **kw)` and `Dat.manager.create(spec, *, path=None, **kw)` create and run nothing. The keywords of both merge into `dat.kwargs` (as data, braces kept) and are the spec's expansion variables: an undotted `{name}` anywhere in the spec, `dat.name` included, is `dat.kwargs.name` (the spec's own updated by the call's, each the value the run receives), else `dat.defaults.name` (new key), else a built-in. `dat.preds` (new key) maps pred names to templates, expanded at create; each must come out a string, number or bool and no name is `db/...`. They are the dat's own preds, after its kwargs and results (a later source wins), so a ledger seal writes them as rows on the value. `rev.run(spec, **kw)` fills `dat.name` with the same variables; its memo key keeps the `dat.preds` template (the expansion is made when the dat is) and quotes the expanded spec before the dat is made, so a brace in a value is no longer read twice. Docs: `spec-format.md`, `concepts.md`, `overview.md`, `README`, `DAT API`, `DAT Class API`, `DAT Manager API`, `DAT Dat`, `dat.md`, `DAT Ledger`; demo-walkthrough and api-walkthrough re-executed. **Breaks, no shim:** (1) `Dat.manager.run(dat)` (run in place) and `Dat.manager.run(dat, *args, **kw)` (fork from a dat) are `TypeError`: a dat runs once, by the call that makes it; its recipe runs again as a new dat with `Dat.manager.run(dat.get_spec(), **kw)` (a stored spec holding a literal brace is quoted first, `Dat.ns.quote_spec`, its `dat.name` put back). (2) `Dat.create(path, spec)` is `Dat.create(spec, *, path=None, **kw)`: `path` is keyword-only (every caller in the repo already named both). (3) `DatManager._prepare_dat_path` is gone (`_place` takes `now=`). (4) `dat.defaults` and `dat.preds` are reserved; a spec using either for something else changes meaning.

## 2.49.0 — 2026-11-02

- **`L.at` names a revision by a timestamp (minor).** `L.at("2026-11-02")`, `"2026-11-02T14"`, `"2026-11-02T14:30"`, `"2026-11-02T14:30:15"` (a space may replace `T`) is the latest revision whose `db/time` is at or before the start of that span, read in the display zone (`db db/timezone` at the top, UTC with none) unless the stamp ends `Z` or `±hh:mm`; a DST-ambiguous or skipped local time is read with `fold=0`; before the first stamped revision it is `KeyError`. Both stored `db/time` forms parse (`Z` and the 2.44.0 offset form). Order: digits, version, timestamp, tag; a `db/tag` that parses as a timestamp is `ValueError`. Docs: `DAT Ledger` (`at`, `db` rows). **Breaks:** a tag named like a timestamp can no longer be added.

## 2.48.0 — 2026-11-02

- **A `.datconfig.yaml` `mounts:` key is the mount's name, `mnt.<prefix>`, as `t.ns.mount` takes it (minor).** One spelling for a mount: `mounts: {mnt.demo_game.etl: demo_game/etl}` asserts the rows `db/mount/demo_game.etl`; a key outside `mnt.` (`demo_game.etl`, `mnt` alone) is `ValueError` naming the `mnt.<prefix>` form, and nothing is written. `t.ns.mount` and the config share the one check (`dvc_dat.ledger.fn.mount_prefix`, replacing `refuse_mnt`). Docs: `DAT Ledger`, `DAT Namespace API`, `concepts.md`; ledger-just, ledger-dats and ledger-values re-executed. **Breaks:** a config key `pkg.etl: pkg/etl` → `mnt.pkg.etl: pkg/etl`.

## 2.47.0 — 2026-11-02

- **Stamps are stored UTC; the zone times print in is a ledger setting, `db db/timezone` (minor).** Reverses 2.44.0's fixed zone. `db/time` and `sealed` are UTC again, `YYYY-MM-DDTHH:MM:SSZ`, whatever the setting. `t.add("db", "db/timezone", "America/Los_Angeles")` sets the display zone from that revision on; any revision may change or remove it (absent: UTC); the name is checked with `zoneinfo` when added (`ValueError` on an unknown zone or a subject other than `db`). `rev.timezone` is the `ZoneInfo` as of a revision and `rev.show_time(stamp)` a stored stamp printed in it (ISO 8601 with the offset); a `Row` of `db/time` or `db/sealed-at` prints in its revision's zone, `just history` in the head's, and the clock built-ins of a ledger namespace's `expand` are in its revision's zone (a transaction's `t.ns`, its snapshot's). Docs: `DAT Ledger` (`timezone`, `show_time`, `sealed`, stamps, `db` rows, `ledgers:`), `DAT Namespace API`, `expand.md`, `overview.md`, `concepts.md`; three demo notebooks re-executed. **Breaks, no shim:** `Ledger(..., tz=)`, `L.tz`, the `db/tz` row and a `ledgers:` entry's `{location: ..., tz: ...}` form are gone (an entry is a location again); stamps end `Z`, not an offset.

## 2.46.0 — 2026-11-02

- **"Sandboxed" code is "fenced", "unsandboxed" code is "resident" (minor).** A rename, behavior unchanged: fenced code runs in a fresh interpreter with the loader hooked, its version the files it imported; resident code runs in the ledger's own process, its version the whole repo commit. The module `dvc_dat.ledger.sandbox` is `dvc_dat.ledger.fence` (`run_fenced`, `load_fenced`, `fence_code_at`), `Code.sandboxed` is `Code.fenced`, the provenance `eval:sandbox` is `eval:fenced` and `eval:unsandboxed` is `eval:resident`; error messages, docstrings, docs, figures and the demo notebooks (re-executed) say the new words. **Breaks:** the import path, `Code.fenced`, and the two provenance strings a `where={"db/provenance": ...}` query names; rows already written keep the old strings.

## 2.45.0 — 2026-11-02

- **`t.ns.mount` names the mount `mnt.<prefix>` explicitly (minor).** `t.ns.mount("mnt.plane", root="plane", repo=...)` writes the rows `db/mount/plane` and its names load as `mnt.plane...`, so the source shows which code is mounted. An `at` outside `mnt.` (`"plane"`, `"mntx"`, `mnt` alone) is `ValueError` naming the `mnt.<prefix>` form; nothing is prefixed for you. The rows, `ns.mounts()` keys and `.datconfig.yaml` `mounts:` keys stay the bare prefix. Docs: `DAT Namespace API`, `DAT Ledger`, `mount-commands.md`; the demo notebooks mount under `mnt.` and are re-executed. **Breaks:** `t.ns.mount("plane", ...)` → `t.ns.mount("mnt.plane", ...)`.

## 2.44.0 — 2026-11-02

- **`expand` is a `Namespace` method; the ledger namespace counts `{unique}`; a ledger has a zone (minor).** `ns.expand(text, **vars) -> str`, `ns.expand_spec(spec, **vars)` and `ns.quote_spec(spec)` are methods of every namespace, so `Dat.ns`, `manager.ns`, `rev.ns` and `t.ns` each expand through their own names (`rev.ns.expand("{mnt.cfg.x}")` reads the ledger's mounts at that revision); vars are keywords; the template is positional only. On a ledger namespace `{unique}` counts until the name is free (no `db/alias` names a value by it, no folder at it under the data folder): a whole path segment `events/{unique}` is `events/1`, `events/2`; a suffix `baseline{unique}` is `baseline`, `baseline_2`; `t.ns.expand` also skips the names its transaction minted or aliased, so ten mints in one transaction are ten names. A function result's `path` template and a `rev.run` dat's `dat.name` count this way. `Ledger(location, create=True, tz="America/Los_Angeles")` (or `tz:` in a `ledgers:` entry, `{location: ..., tz: ...}`) writes `db db/tz` in the creating transaction, read once at open as `L.tz` (UTC when none); the clock built-ins of a ledger namespace and the stamps `db/time` and `sealed` are in that zone, ISO 8601 with its offset (`2026-11-01T14:03:22-07:00`, `+00:00` on UTC) instead of UTC `Z`; a later `db/tz` add or remove is `ValueError`. Docs: new `expand.md` (the grammar on one page; `spec-format.md` points to it), `concepts.md`, `overview.md`, `mount-commands.md`, `DAT Namespace API`, `DAT Manager API`, `DAT Ledger` (`tz`, `db/tz`, stamps), `DAT Dat`, `dat.md`. **Breaks:** (1) `Dat.manager.expand` and `Dat.manager.expand_spec` are gone: use `Dat.manager.ns.expand(text, **vars)` / `.ns.expand_spec(spec, **vars)`, or `Dat.ns`; `dvc_dat.core.expand`/`expand_spec` are the bodies, taking a resolver, and `_escape_braces` is `quote_spec`. (2) `expand` returns a str always: a reference to a dict, list, class or object is `TypeError` (the object is `ns.load(name)`); only `expand_spec` inlines a value that is exactly one reference. (3) A lone `{` or `}` is `ValueError` (references do not nest, `{a.{b}}`); a literal brace is `{{`/`}}`. (4) A whole-segment `{unique}` in a ledger `path`/`dat.name` template counts from `1`, not `""`. (5) Stamps carry an offset, not `Z`. Migration: rename the calls; vars dict → keywords.

## 2.43.0 — 2026-10-31

- **A ledger name is a Python identifier, `[a-z][a-z0-9_]*`, and is its database name (minor).** The 2.40.0 rule is inverted: a name in `ledgers:` is lowercase letters, digits and underscores, a letter first, and not a Python keyword; a hyphen is `LedgerError` naming the rule. Every entry therefore has the attribute form `ledgers.<name>` (the hyphen hint on `AttributeError` is gone, and `dir(ledgers)` lists every name), and a Postgres ledger's database carries the ledger name unchanged, no hyphen-to-underscore mapping. Naming convention (DAT Ledger § Many ledgers): `games`, `prod_assets`, `dev_assets`, `prod_run26`, `results`, `official`, `exp`, owner generations `do26`, `ar26`, `ci26`, throwaways `tmp<n>`, branches `branch_<name>`. **No legacy:** a config with a hyphenated name is refused; rename the entry (ledgers restart from scratch).
- The site carries a generated API reference (`just docs`).

## 2.42.1 — 2026-10-31

- **No legacy ledgers: the branches that read older forms are removed (patch).** Nothing in an existing ledger or store is retained, so the new form is the only form. Removed: (1) `_hash_dat`'s 2.x rule (every file as bytes, name included, when `_result_.yaml` lacks `dat.hash: functional`): every dat hashes by the functional rule, so a 2.x hash fails `verify()` and a verifying load is `ValueError`; (2) `_standing_of`'s 2.13 rule (`dat.rolling`, `dat.referenceable`, sealed inferred from `dat.run_time` or `$MANUAL`): a results file with no stamped `dat.standing` is `open`, `rolling` when its spec demands it; (3) `art:` names (`ART_PREFIX`, `_art_key`): `load("art:x")` is a plain name, `KeyError` when no dat or artifact holds it; (4) a 2.13 sidecar's singular `name`: `reindex()` keys `names` only; (5) `_earned` reading a run record from a dat's own results (pre-3.0): a dat with no `run/` has no run record to cap it. Docs: `concepts.md`, `spec-format.md`, `DAT Dat`, `DAT Manager API`. Migration: none; a ledger or store written before this is not read.

## 2.42.0 — 2026-10-31

- **A sandboxed body creates no process: `ConfinedProcess` (minor).** Under the sandbox's guard the audit events `subprocess.Popen`, `os.system`, `os.exec`, `os.posix_spawn` and `os.fork` raise `ConfinedProcess` (a `LedgerError` and `PermissionError`, beside `ConfinedWrite` and `ConfinedNetwork`, exported from `dvc_dat.ledger`) naming the call, before the process exists: a child's reads and writes are beyond the hook, so `subprocess.run(["sh", "-c", "cat /etc/hosts > /outside/x"])` no longer sealed as `eval:sandbox` while writing outside. Nothing is sealed. The worker's own fork happens in the server, outside the guard; an unsandboxed (base-mode) body may run a subprocess as before. Docs: `DAT Ledger` § Sandboxed functions, the `sandbox.py` docstring. Migration: a mounted body that runs a tool moves out of the mount and runs unsandboxed.
- **A URN survives deleting a same-hash twin (patch).** Two dats with equal content share one `sha256:` key in `_index_.json`; deleting the one holding it (`Dat.delete()`, or `overwrite`) dropped the key and `load("sha256:...")` was `KeyError` until `reindex()`. Now a URN the index misses is looked for in the dat folders as `reindex()` does (each saved dat's `dat.sha256` read from its `_result_.yaml`, nothing re-hashed), the index re-keyed to the first dat holding it, and that dat loaded; `KeyError` only when none does. No on-disk format change. Docs: `concepts.md` § One namespace, one index.
- **`target_exists: overwrite` deletes only inside the dat folders or the art folder (patch).** An absolute `dat.name` (or a `..` name) outside every dat folder and the art folder with `overwrite` is `ValueError`, raised before anything is removed, as `{cwd}` is. Overwrite inside the dat folders is unchanged. Docs: `spec-format.md` § `target_exists`. Migration: a spec overwriting outside the store names a path inside a dat folder, or removes the old folder itself.

## 2.41.1 — 2026-10-31

- **On a ledger project `Dat.delete()` and `Dat.create` with `target_exists: overwrite` onto an existing dat refuse (patch).** Both raise `TypeError` before touching the cache, the index or the folder: a ledger only appends rows and never reclaims saved bytes, so a delete cannot do what it promises. To stop a dat being in the current view, retract its rows in a transaction (`del t[s]`). A ledger project is one whose `ns` is a `LedgerNamespace` (`ledger:` alone, or `namespace: ledger`), the same test that refuses `Dat.ns.mount`. `overwrite` onto a path that does not exist still creates; a project with no ledger is unchanged. Docs: `DAT Ledger` § Revisions and transactions, `DAT Class API` `delete`. Migration: on a ledger project, replace `delete()`/`overwrite` with a retraction, or a fresh name.

## 2.41.0 — 2026-10-31

- **A ledger-mounted name starts `mnt.`; every other name imports (minor).** On a ledger, `rev.ns.load("mnt.plane.measure.length")` resolves through the mount `db/mount/plane` (the segment after `mnt.` matched longest prefix first, as before), and `rev.ns.load("plane.measure.length")` is always the import, whatever is mounted, so the two halves never clash and no clash check exists on the ledger path. `mnt` alone, or a `mnt.` name under no mount, is `ImportError` naming the mounts. The rows stay `db/mount/<at>` and `mounts()` stays `{at: {...}}`; `t.ns.mount` and a `.datconfig.yaml` `mounts:` key refuse an `at` whose first segment is `mnt` (`ValueError`, the resolver adds it). A mounted `Fn`'s name is the `mnt.` form everywhere: its repr (`<Fn mnt.plane.measure.length@2.7.1>`), `db/fn`, the `fn` dependency item, `eval:` items and `db/by`; `x --list`/`just mounts` list `mnt.<at>`, and `.dat/targets.just` recipes run `mnt.` targets. A run function a spec names in `dat.do`, a `base:` and a nested `rev.run` inside a mounted body name mounted things as `mnt.`. `Code`'s unit (`plane@2.7.1`) and the `db/repo/<repo>/<package>` clock keep the bare package. The in-process `Dat.ns.mount` is unchanged. Docs: `DAT Namespace API` § On a ledger, `DAT Ledger` (`ns`, `t.ns`, `Fn`), `mount-commands.md`, `concepts.md`; the demos and `api-walkthrough-ns.svg`. Migration: prefix every ledger-mounted name with `mnt.`, in code, specs (`do:`, `base:`, `main:`) and command lines; memo entries written before carry the bare name and miss once.
- **An unlocked transaction re-checks the version clock and a value's names at commit, inside the write lock (patch).** `_write` reads the head once already; now a `db/repo/<repo>/<package> db/version` add at or below the head's version is dropped (the clock never moves back, though another writer committed a higher one after this transaction opened), and a naming (`name=` on a seal, `v.name = ...`) retracts every other name the head holds for that value (a rename committed meanwhile no longer leaves two names). Only commits carrying such ops pay, one row lookup each. A bare `t.add(name, "db/alias", ...)` still adds a name and retracts none. Docs: `DAT Ledger` § the code clocks, § naming.
- **Call-site run arguments are data (patch).** `Dat.manager.run(spec, pattern=r"\d{3}")`, `x train 'pattern=\d{3}'` and `rev.run(spec, fmt="{{x}}")` hand the run exactly what was passed: the braces of call-site args and kwargs are escaped before they are merged into `dat.args`/`dat.kwargs`, so the spec's expansion at create leaves them literal (they raised `KeyError` or lost a brace). The spec's own templates, `--set`/`--json` values and `dat.base` expand as before. Docs: `cli.md` § Arguments, `spec-format.md`.
- **A revision is named by a row: `(db, db/tag, name)` (minor).** `t.add("db", "db/tag", "2026-Q4-official")` names the revision that transaction commits, and `L.at("2026-Q4-official")` reads it. `at` resolves a digit string as a revision, `M.m.p` as a release (`db db/version`), any other str as a tag; an unknown str is `TypeError` as before. `db/tag` is the one `db/` predicate fixed at `many`, so a revision may hold several names; a name is never reused (one added before, even since removed, is `Exists`, nothing written); its subject is `db` and it is neither digits nor `M.m.p` (`ValueError` at `add`). `bump(t, "db")` is the other route to a named state, a version rather than a word. Docs: `DAT Ledger` `at`, § the `db/` vocabulary. Migration: none.

## 2.40.1 — 2026-10-29

- **A `ledgers:` section no longer makes the project a ledger-namespace project; `namespace: ledger` does (patch).** In 2.40.0 the presence of `ledgers:` made `ns` a `LedgerNamespace`, which refuses `Dat.ns.mount`, so a project whose `manager:` mounts its own names (a custom `DatManager` subclass) failed at import once it listed its ledgers. Now: `ledger: <location>` alone still gives the ledger namespace (no existing project changes); `ledgers:` alone keeps the plain `Namespace`, and `x TARGET` is the bare run there; `ledgers:` with the new key `namespace: ledger` gives the ledger namespace and the ledger-run `x`. `L`, `Ledger()` and `ledgers.<name>` resolve exactly as before in every case. `namespace:` takes only `ledger`; another value, or `namespace: ledger` naming no ledger, is `ValueError`. Docs: `DAT Ledger` § Many ledgers, `DAT Dat` § Configuration, `cli.md`. Migration: a 2.40.0 project that relied on `ledgers:` for its ledger namespace adds `namespace: ledger`.

## 2.40.0 — 2026-10-29

- **Many ledgers: a `ledgers:` section, named handles `ledgers.<name>`, and `L`, the active ledger (minor).** `.datconfig.yaml` may name several ledgers, `ledgers: {<name>: <location>, ..., default: <name>}`, each location what `Ledger(location)` takes (a folder relative to the file, or a Postgres DSN). Names are lowercase letters, digits and hyphens, a letter first; a generation is the two-digit year, `exp-jb-26`, a second in the year `exp-jb-26b`. `from dvc_dat import ledgers`: `ledgers.record` / `ledgers["exp-jb-26"]` is that entry's `Ledger`, opened once per process; a hyphenated name takes the item form only (`ledgers.exp_jb_26` is `AttributeError` naming `ledgers['exp-jb-26']`). `from dvc_dat import L`: the active ledger, a `Ledger` resolved at each use, never at import: `DAT_LEDGER` (now also an entry's name, else a location as before), else `ledgers: {default: ...}` from `.datconfig.override.yaml` beside the config (merged over the committed section by name), else the committed `default:` if present. A section with neither is `LedgerError`, one line naming `DAT_LEDGER` and the override file; nothing falls back to a shared ledger. `Ledger()`, `just run`/`x` and the project namespace open the same active ledger, which alone asserts the config's `mounts:`. `Ledger(create=True)` in a `ledgers:` project makes the active entry. The single `ledger:` key is unchanged, the one-ledger project; `ledger:` and `ledgers:` together are `LedgerError`. `dvc_dat` now exports `L` and `ledgers` beside its four classes. `copy`, rollover and `ice` are not built. Docs: `DAT Ledger` § Many ledgers, `L`, `ledgers`; `DAT Dat` § Configuration. Migration: none.
- **`db/version` is the version predicate on every subject; the release row is `db db/version` (minor).** One rule, no exceptions: `db/<p>` is a predicate the ledger interprets, on any subject; everything bare is the user's. `bump(t, s)` reads and writes `s`'s `db/version` on every subject, user subjects included, and `bump(t, "db")` (`just bump db`) writes the release as `(db, db/version, M.m.p)`, which `L.at("M.m.p")` reads (signature unchanged). A `db/version` object must be a `MAJOR.MINOR.PATCH` string: anything else is `ValueError` at `add` (and `update`). Cardinality: every `db/` predicate is fixed at `one`; bare `version` and `commit` lose their fixed `one` and are plain user predicates (`one` by default, declarable `many`), free text the ledger never reads. **No alias, no migration:** a ledger written before this release keeps its release and `bump`ed versions under bare `version`, which `L.at("M.m.p")` and `bump` no longer read. To carry a version forward, re-add it under the new predicate, e.g. `with L.transaction(by=..., why="release") as t: t.add("db", "db/version", L.at()["db", "version"])` (likewise per bumped subject); `L.at` finds only releases written after that.

## 2.39.0 — 2026-10-29

- **The ledger verbs ship in the package: `just values`, `value`, `history`, `why`, `set`, `index`, `bump` (minor).** `dvc_dat.just` carries them beside `run` and `mounts`, each `python -m dvc_dat.ledger.recipes VERB ARGS` (the module was the demo folder's `ledger_recipes.py`), so a project importing the file has them, and one that keeps a recipe of the same name calls the module from a hand recipe. The interpreter is `$DAT_PYTHON`, else `.venv/bin/python` beside the justfile, else `python3`. A refusal prints `<Error>: <message>` and exits 1; no verb exits 2. The demo folder's `justfile` and `ledger_recipes.py` are gone; ledger-just, q-cli and demo-etl import the package's file. A project justfile that imports `dvc_dat.just` and defines one of the seven names now needs `set allow-duplicate-recipes`, or the hand recipe renamed. Docs: `cli.md` § The ledger verbs.
- **The memo records the full platform at write and judges it by the ledger's memo policy at lookup (minor).** Every run's memo entry now stores, beside the short `platform` item, a `platform/record` item: OS, machine, full Python version, CPU model, and the NVIDIA card, driver, CUDA (torch's build) and torch versions when present (`null` when not), captured where the function ran (the sandbox worker for a mounted function). A lookup hits only when `policy(stored record) == policy(current record)`; the policy is named by the row `(db, db/memo-policy, <name>)`, written as `platform` by a new ledger's first transaction and read as `platform` when absent. Built-ins: `platform` (the default, byte for byte today's `<os>-<machine>-py<X.Y>`, so every existing entry keeps hitting) and `card` (platform, card and driver). Change it with `t.add("db", "db/memo-policy", "card")`; every entry, old or new, is then judged by the new policy. `register_policy(name, fn)` adds one in code (process-local; an unregistered name is `LedgerError` at the lookup). `deterministic=True` on `Fn.__call__` and `Rev.run` adds card and driver to the match for that lookup; `deterministic` joins the reserved control options, so a function key of that name goes through `kwargs=`. An entry written before this holds only `platform` and never matches a policy that reads another field. Each store handle keeps an in-memory index of the policy's reduction of every entry, stamped with the policy and rebuilt once when it changes; a pre-filter only. New entries' subjects differ from what the same run sealed before (the trace has one more item); old entries are untouched. Docs: `DAT Ledger` § Memoization and the platform.
- **Deep scan round 4 leans (patch).** Inline YAML: a mounted string is parsed only when its first line is `yaml` alone (`"""yaml\n...`); `format: yaml`, `yaml-based pipeline` and `YAML: 1` load as the strings they are (they loaded as `None`, `-based pipeline` and a `ParserError`). A bare folder on `sys.path` (a namespace package, no code) no longer blocks a mount of its name. The memo: a row read whose subject looks like another dependency item (`ref:thing`, `code/review`, `q:stuff`, `eval:x`, or a read of a `db/alias` row) is checked as the row read it is; before, it was a stale hit, a re-run on every call or an alias check; the item keys are unchanged. A memo key JSON would collapse into another call's is `TypeError`: a dict key that is not a `str`, a NaN or an infinity (`{1: 'a'}` and `{'1': 'a'}` shared one entry); a tuple is still its list. Migration: str keys for a dict.
- **Deep scan round 4, the items still open on 2026-10-29 (patch).** Core: `target_exists: overwrite` never deletes a folder holding the working directory, a dat folder, the artifact folder or the config's folder (`name: ..` or `.` emptied the project or the data folder), `ValueError` naming it; a namespace adopted by a second `DatManager` no longer re-homes the first (`m1.run` creates in `m1`); `Dat.manager.run(target, /, ...)`, so a keyword named `target` reaches the function or the spec's `dat.kwargs`; a named list merges in order (a name removed then given again is back) and a `remove: true` entry with nothing under it never reaches the stored spec; a folder entry (`train/fast.yaml`) is no longer hidden by a file of its first part (`train.yaml`); a numpy array mounted as a value loads; a name walked through something that is not a mapping is missing (`KeyError`, so `default=` answers), not `ValueError`; two loadables with one stem are refused by name (`KeyError`), not a `TypeError` from deep inside. Command line: the first word is the TARGET, never parsed (`x k=1` is `cannot load 'k=1'`, exit 2); a negative number (`-1`) is a fixed argument, not an unknown option; a mounted file that does not parse is one line on stderr, exit 2, and `x --list` lists the other names, marking it; `x --list` lists `mount(value=...)` names; `just run` with no `run:` key works from a project path holding a space. Ledger: a sandboxed call interrupted between request and reply (a `lock=` alarm) retires the warm server, so the next call no longer reads the previous call's reply; `os.open(rel, ..., dir_fd=fd)` in a sandboxed body is checked against the folder `fd` names, not the working directory; a transaction that committed stays committed when a post-commit hook raises (its state was left `committing`); a value class defined inside a function is `TypeError` at the seal (it sealed but never loaded); a transaction keyword is checked against its predicate's `db/type`, nothing written (the row landed and the read raised); a recorded dependency item that no longer parses is a miss, not a `JSONDecodeError` from the memo lookup.
- **A nested run under another mount runs in a fresh child; an unsandboxed one nested in a sandboxed body is refused by name (patch).** Inside a sandboxed body, a nested `run` of a function under the body's own mount still runs in-process (its loads its own entry's); one under another mount is asked for up the child's channel and runs in a fresh child forked from the warm server, as fresh as a top-level call, so it sees nothing the caller loaded or changed. A nested call of an unsandboxed (unmounted) function is `NotEvaluated`, naming the running body's mount and the function; before, it ran base-mode inside the worker or failed on its checkout.
- **An idle sandbox server is retired (patch).** The warm `python -I` server a sandboxed call forks from stops after `sandbox.IDLE_SECONDS` (600) with no call; the next call starts a fresh one. Before, it lived until the process exited.
- **An unsandboxed body that reads a file of its repo outside the dats is refused: `UntracedRead` (Eval § 5.3; patch).** While a base-mode (unmounted) function's body runs, a file of its repo checkout opened to read (`open`, `Path.read_text`, a library such as `yaml` reading it), outside the dat folders, the art stores, the ledger's folder and its `path` folder, raises `UntracedRead`: the `code/<repo>` commit vouches for the code it imports, not for a config it opens. Imports, the ledger's own reads and writes are unchecked; the interpreter's folders (a `.venv` inside the repo) are not the repo. Migration: mount the function (its reads are then traced by their bytes) or read the file through the ledger.
- **A sandboxed body's `code` item holds the mounted files it opens and every module it imports (legs 7 and 8; patch).** A mounted file a body opens to read (`open`, `Path.read_text`, a library reading it), a config or a yaml beside its module, is in its `code` item by its bytes, as a file read through `ns.load` already was, so an edit to it is a miss, not a stale hit. A nested run's `code` item now holds a module its caller loaded first (a third-party module, a mounted one imported by name), with what that module's first import pulled in; before, only modules new to the process counted, so the nested entry missed them. Entries sealed before this keep their old item: re-run to replace it.
- **Deep scan round 4 questions, the five that are bug fixes (patch).** A sandboxed body's `code` item now holds every mounted file it read through the namespace (a yaml/json spec, a `.py` literal) by its bytes, beside the modules it imported, so a committed edit to such a file is a miss, not a stale hit; a run that reads none keeps its memo key, and an entry sealed before this keeps its old item (re-run to replace it). A mounted function decorated by an import alias of `ledger_fn` (`from dvc_dat.ledger import ledger_fn as lfn`) is a ledger function (`kind` `"ledger"`), not a dat's run function. `--set` / `--json` set the key they name, in order, as cli.md says: a dict or a list replaces what the key held (`--json cfg={}` empties `cfg`; a named list is no longer merged by name); `--set a.b=…` under a scalar `a` the template holds is a command-line error. `.dat/targets.just` sets `allow-duplicate-recipes` (unless the justfile does), so a hand recipe added after the file named it parses and wins instead of breaking every `just` line, and the next rewrite skips it; hand recipes are found by `just --dump`, by body. `by=` a dict that would not read back as written (a non-str key, a tuple) is `TypeError`, as a NaN is.
- **Deep scan round 4 fixes (patch).** Namespace: a dotted name with a `/` segment no longer reads outside its mount (also from a sandboxed body); a folder mounted at a dotted `at` answers to its names; a remount serves the new file, not a cached one or a value mounted there; a `null` in a mounted file loads as `None`; `t.ns.mount` refuses an `at` no dotted name can reach. Ledger: a refused commit drops its bytes while it holds the write lock, and an interrupt after COMMIT never drops them; `t[s] = {...}` with a refused key writes nothing; a `lock=` body restores the caller's `ITIMER_REAL`; one body running a package at two versions moves the clock to the higher; `subjects` keeps row order past 10**6 rows in one revision; a NaN or infinity in a stored JSON row or `by=` is `TypeError`; `Ledger(create=True)` refuses a `.datconfig.yaml` that is not a mapping; `Ledger("")` is `TypeError`. Core: forking a dat (`run(dat, k=v)`) always lands beside it, whatever its `target_exists` (an `overwrite` parent was wiped, a `use` parent came back unrun), and keeps its stored braces literal; `create` with `overwrite` wipes the old folder only once the new spec is made, and drops the old cached object; a `dat.base` cycle is `ValueError`; `save()` of a `_spec_.json` dat works; `arg_value` keeps padded text, `1e999` and over-deep JSON as typed; a dotted `--set` under a scalar is `ValueError`.

## 2.38.0 — 2026-10-27

- **The code clocks' predicates are under `db/`: `db/repo/<repo> db/commit` and `db/repo/<repo>/<package> db/version` .** Every predicate the ledger writes or interprets carries `db/`; these two were the bare exceptions. Subjects are unchanged. As `db/` predicates they are fixed at `one`, hidden from `preds()`, kept by `t[s] = {...}`, and skip the `db/type` check. The seal's clock advance, `clean=True`'s `NotClean` check, the docs (`DAT Ledger` § Versioning) and the demo sheets read the new names. **No alias, no migration:** a ledger holding bare `commit` / `version` clock rows is not read; `clean=True` against it raises `NotClean` (no `db/commit`) until the next clean run writes the clocks. Migration: `rev["db/repo/r", "commit"]` → `rev["db/repo/r", "db/commit"]`; `rev["db/repo/r/p", "version"]` → `rev["db/repo/r/p", "db/version"]`. User `version` / `commit` predicates (`bump`, `db version`) are untouched.

## 2.37.1 — 2026-10-27

- **`rev.history(*pattern, since=)` replaces `rev.rows`.** The history of a pattern, unfolded: every row at or before the revision, removes included, in `(rev, ord)` order; `all` is the same pattern folded. `Transaction.history` reads it at `previous_rev`. The class `Row` keeps its name; a traced read is still recorded under the call name `rows`, so stored dependencies replay unchanged. **Removed, no alias:** `Rev.rows`, `Transaction.rows`. The demo sheets and `DAT Ledger` (`^history`) follow.
- **`Ledger(location=None, *, create=False)`: the first parameter is `location`, not `path`.** A location is a folder (a `Path`, or a `str` that is not a DSN) or a DSN `str`; `None` finds it as before. The attribute `L.path` is unchanged, and the art store still rides the DSN's `?art=`. Migration: `rev.rows` → `rev.history`; `Ledger(path=...)` → `Ledger(location=...)` (positional callers unaffected).

## 2.37.0 — 2026-10-27

- **`ns`, one namespace object on `Dat`, on a revision and on a transaction; it replaces `Dat.do` and `rev.resolve`.** `Dat.ns` is the default world's namespace (the class `Namespace`, exported from `dvc_dat`): `load(name)`, `mount(...)`, `name_of(obj)` as before, and `mounts()`, the mount table, `{prefix: location}` (a file, a folder entry, or a module's import name; a `value` mount has no location and is not listed). Every manager's is `manager.ns`, and `DatManager(..., ns=)` / `load_dat_config(..., ns=)` adopt one. On a ledger the object is a `LedgerNamespace`: `rev.ns` at a revision, so `rev.ns.load(name)` is what `rev.resolve(name)` was, and `rev.ns.mounts()` is the `db/mount` rows as `{prefix: {"root": ..., "repo": ...}}`; `t.ns` at the transaction's `previous_rev`, whose `mount(at, *, root, repo)` writes the two rows `db/mount/<at> db/root` and `db/repo` through `t.update` and needs no `lock=` (`t.ns.load` reads, so it does). A mount anywhere else in a ledger project (`Dat.ns.mount`, `rev.ns.mount`) is `TypeError` naming `t.ns.mount`. The spec key `dat.do:`, the run function, is unchanged. **Removed, no alias:** `Dat.do`, `DatManager.do` and its `do=` keyword, the class `Do`, `Do.keys()`, `Rev.resolve`, `LedgerDo` (now `LedgerNamespace`), and the module-level forwarder `dvc_dat.do.do` (now `dvc_dat.do.ns`). **Migration:** `Dat.do.load(x)` → `Dat.ns.load(x)`; `do = Dat.do` → `ns = Dat.ns`; `DatManager(..., do=d)` → `ns=d`; `do.keys()` → `ns.mounts()`; `rev.resolve(name)` → `rev.ns.load(name)`; `t.update("db/mount/p", {"db/root": r, "db/repo": g})` → `t.ns.mount("p", root=r, repo=g)` (the `update` still works). `DAT Do API` is now `DAT Namespace API`, with § On a ledger; the demo sheets read `Dat.ns`, `rev.ns.load` and `t.ns.mount`.

- **A transaction reads the previous revision and writes the next.** `Transaction` has the revision's read verbs, each at `t.previous_rev`: `get`, `all`, `rows`, `refs`, `values`, `value`, `select`, `load`, `in`, and `t[s, p]` / `t[s]` as a read (`t[s, p] = o` / `t[s] = {...}` still write). The body's own pending writes are not seen until it closes, the rule `t[s] = {...}` already had. Like `previous_rev`, they need `lock=`; unlocked they raise `Unlocked`. q-triples and ledger-triples read `t[s]` in a body instead of `t.previous_rev[s]` and state the rule.

- **`t.ns.mount(at, *, root, repo=None)`: `repo` defaults to the project's own repository.** The default is the git checkout holding the `.datconfig.yaml` `Dat.manager` was loaded from (`DatManager.load_dat_config`), named as `env.discover()` names repos (its `pyproject.toml` `[project].name`, normalised, else its folder name), so the `db/repo/<name>` rows agree. No `.datconfig.yaml`, or one in no git checkout, and no `repo=` is `ValueError` naming both. A mount of another repository still names it. q-dats and q-cli mount without `repo=`; q-values, ledger-dats, ledger-values and demo-etl mount a separate repo and keep it.

## 2.36.0 — 2026-10-27

- **`Transaction.update(subject, record)` writes a record as an `add` per key.** A `list` under a `many` predicate adds each element; any other value is one row. It reads nothing and retracts nothing, so it needs no `lock=`, and `db/` keys are taken as `add` takes them (`db/value` refused, a `db/alias` object a str): a mount is `t.update("db/mount/<prefix>", {"db/root": ..., "db/repo": ...})`. A non-dict record or a key that is not a non-empty str is `TypeError`, and a refused record writes no row. Unlike `t[s] = {...}`, which makes the rows equal (retracts what the dict omits, needs `lock=`) and refuses `db/` keys. The demo sheets mount with one `update`. Migration: none; the two-`add` mount form still works.

## 2.35.0 — 2026-10-26

- **`Dat.manager.run(target, *args, **kwargs)` is the one way to run a dat outside a ledger; `Dat.do` is the namespace only.** `run` is a fixed `DatManager` method: a `Dat` runs in place (no arguments; refused once sealed) or forks a new dat from its spec (with arguments); a template spec, or a dotted name of one, is forked (`args` replace `dat.args`, `kwargs` update `dat.kwargs`), the new spec creates a dat, and it runs; a callable, or a dotted name of one, is called. Every target form behaves exactly as `Dat.do(...)` did, in a ledger project too (names through the ledger's mounts). The run machinery — the `run/` record, dependencies, the seal on return — is the manager's private `_execute`; a project wanting other run machinery subclasses the manager, not `Dat`. `x` / `just run` without a ledger call `Dat.manager.run`, and `--dry-run` prints that call. `Dat.do` stays the namespace (`Dat.do.load`, `.mount`, `.name_of`, …) and is no longer callable: `Dat.do(x)` is Python's ordinary `TypeError: ... object is not callable`. `dat.run` is unchanged: the run record, the `run/` sub-dat. **Removed, no alias:** the call form of `Dat.do` / `Do` (`Do.__call__`), and `DatManager.execute`. **Migration:** `Dat.do(x, ...)` → `Dat.manager.run(x, ...)`; `manager.execute(dat)` → `manager.run(dat)`; `do = Dat.do; do("name")` → `Dat.manager.run("name")`. The demo sheets and docs read `Dat.manager.run`; q-dats § Running a dat shows the run and its record.

## 2.34.0 — 2026-10-26

- **`Dat.manager.expand_spec` merges `dat.base`, then fills every `{…}`.** One expansion, never one kind without the other: `expand_spec(spec, vars=None)` merges the spec over its `dat.base` chain (names, specs or a list, later entries winning, recursively, bases named through the manager's `do`, so through the ledger's mounts in a ledger project), drops `dat.base`, then expands every string. A spec that is not a dict is only expanded. `Dat.create`, the `Do` template fork, `x` and `rev.run` merge exactly as before. This returns `expand_spec` to covering bases: in 1.x `do.expand_spec(spec)` *was* the base merge, which 2.0 renamed `resolve_base`, 2.33 `merge_bases`. **Removed, no alias:** `Dat.do.merge_bases` (and `LedgerDo.merge_bases`); use `Dat.manager.expand_spec`. The module function `dvc_dat.core.expand_spec` stays the pure `{…}` filler. q-dats § Dat creation reads load, expand, create.

## 2.33.0 — 2026-10-26

- **`Do.resolve(spec)` becomes `Do.merge_bases(spec)`.** It merges a spec (or the name of one) over its `dat.base`, recursively, and drops `base`; the new name says so and frees `resolve` for `rev.resolve(name)`, the ledger's dotted-name lookup, which is unrelated. Same on `LedgerDo`. `Dat.create`, the `Do` template fork, `x` and `rev.run` call it under the new name. **Removed, no alias:** `Do.resolve`. q-dats step 2 reads load, merge bases, expand.

## 2.32.0 — 2026-10-26

- **One `k=v` grammar on every dat command line: v is JSON, else the text exactly as typed.** `x`, `just run` (through `cli_main`, with or without a ledger), `--set DOTTED.KEY=VALUE`, every fixed argument, and the ledger-just recipes (`values`, `value`, `set`) read a value with `dvc_dat.do.arg_value`: `n=12` an int, `x=1.5` a float, `flag=true` a bool, `x=null` None, `ids=[1,2]` a list, `cfg={"a":1}` a dict, `k='"12"'` the string 12; anything not JSON is the string as typed, so `start=2026-01-01` is the string `"2026-01-01"` (before, a YAML date, refused by a ledger run as not JSON-encodable), `name=foo` is `"foo"`, `e=` is `""` (was None), `yes`/`no`/`~` are strings (were YAML bools / None), and `NaN`/`Infinity` are strings. `--json DOTTED.KEY=JSON` stays strict JSON. **Removed, no alias:** the YAML-scalar reading of command-line values, and the recipes' `k:=v` notation (a `k=v` whose v is JSON is that value). The recipes' `alias=TARGET` is a name, kept as typed. demo-etl passes its dates bare; ledger-just matches `span='[0, 9000]'`.

## 2.31.1 — 2026-10-26

- **A sandboxed dat body names through the ledger's mounts.** The worker's dat world now has a `LedgerDo` bound to the run's revision instead of a plain `Do`, so inside a mounted run function `Dat.manager.do.load(name)`, `do.resolve` (a spec's `dat.base`), `{}` expansion and an `execute` `dat.do` lookup walk the same `db/mount` rows the caller resolved the run through, read from the worker's checkout; a mounted yaml or json comes back a dict, a mounted function its `Fn`. Before, they imported or failed. `mount` in the body is refused (`TypeError`), as in the caller's ledger project; the import guard is unchanged. The body sees the ledger's namespace whatever the caller's world has, so one memo key means one lookup. A project with no ledger is unchanged.

## 2.31.0 — 2026-10-26

- **`by` on a transaction is a string or a JSON document.** `Ledger.transaction(by=...)` and `v.seal(L, by=...)` take a non-empty `str` or a non-empty JSON `dict`; a dict is stored as the `db/tx/<rev> db/by` row under the `json:` tag in canonical JSON and read back as the dict, so a federated identity (a host, a user and its administrators) is structured data rather than an encoded string. A `str` is stored as before; the `eval:` prefix convention applies to strings only. An empty `str` or `dict`, a list, or anything else is `TypeError`, as an empty `str` was. The ledger-just recipes' `history` prints a dict `by` as its canonical JSON.

## 2.30.0 — 2026-10-26

- **One `rev.run` for a ledger function and a dat; `rev.resolve` names through the ledger's mounts.** A dat run is a ledger-function call. `rev.run(target, /, *, seal, clean, path, **kwargs)` takes a ledger function's dotted name (the kwargs its keys), a spec dict, or a dotted name of a spec (a mounted `.yaml`/`.json`, a literal dict in a mounted module, an imported dict) or of a dat's run function (the spec `{dat: {do: <name>}}`), the kwargs merged into `dat.kwargs`. A dat's memo key is the spec with `dat.base` merged, `dat.kind` set, every `{}` expanded once through the ledger's namespace and `dat.name` removed; its run function is an `Fn` of the new `kind` `"dat"`, called with that key through the one `Fn.__call__` (lookup, miss, seal, place) and the one worker loop (`run_here`, whose dat branch creates the dat in the work folder and runs it). `Fn.kind` is read off the function: `"ledger"` for a `@ledger_fn`, `"dat"` for an undecorated one, which runs only through a spec (a direct call is `TypeError`). `rev.resolve(name)` is what a dotted name denotes at the revision: the `db/mount` rows longest prefix first; a mounted data file a dict, a mounted function its `Fn` (read off the file, never imported here), a mounted literal its value; a name under no mount imported, a `@ledger_fn` its `Fn`. In a project whose `.datconfig.yaml` names a ledger, `Dat.manager.do` is a `LedgerDo` (exported from `dvc_dat.ledger`): the `Do` interface answered from the ledger's mounts at the head, `mount` refused (`TypeError`), so a ledger project names things once, in `db/mount` rows (`mounts:` in the config); a project with no `ledger:` key keeps the plain `Do`. A plain `Dat.do` of a mounted run function in a ledger project runs it in the calling process, imported through the mounts, nothing memoised. `just run` in a ledger project is `rev.run` for every target, and `.dat/targets.just` reads `@command` functions and `command:` specs off the mounted files. Memo entries are unchanged. **Removed, no alias:** `rev.dat_run` (into `rev.run`), `rev.load_fn` (into `rev.resolve`), `sandbox.run_dat_sandboxed`, `sandbox.load_mounted_run`, `sandbox.run_dat_here`, the worker's `dat_run` op, `rundat._RunName`, `rundat.run_fn`, `rundat.question_of` (the memo key is `rundat.memo_key`). The ledger notebooks read `rev.resolve`; ledger-just mounts `demo_game.etl` on the ledger instead of `Dat.do.mount` in its main, so `train` runs sandboxed.

## 2.29.1 — 2026-10-26

- **Discovery no longer reports a deleted checkout when a live one shares its name.** `env.discover()` skips module folders and checkouts that no longer exist; before, a deleted checkout's modules lingering in `sys.modules`, with its toplevel cached, could win the name (a notebook re-run resolved the previous run's deleted scratch checkout, `commit=None`). Of two existing checkouts with one name, the one the most recently imported module was loaded from wins, not the one whose path sorts last.

## 2.29.0 — 2026-10-26

- **`rev.do` is now `rev.dat_run`, and a mounted dat run function runs in the sandbox worker.** `rev.dat_run(target, **kwargs)` is the run function executed for a dat through the ledger, parallel to `rev.run` for a `@ledger_fn`; `rev.do` is gone, with no alias. A run function under a `db/mount` now runs as a mounted ledger function does: imported in a forked `python -I` child from the mounted tree (never in the calling process), its body confined to the mounts, the dats and its work folder, its `code` item the modules it loaded, provenance `eval:sandbox`. It no longer records `code/<repo>`, so a commit that changes no file the run loaded leaves the next call a hit, and the in-process import no longer has to be the mounted file. The child builds its dat world from the caller's dat folders, art folder and index; names mounted with `Dat.do.mount` are resolved before the spec is shipped. An installed (unmounted) run function still runs in the calling process, recording `code/<repo>`.

## 2.28.0 — 2026-10-25

- **A dat is a ledger value: `dvc_dat.Dat` and `dvc_dat.ledger.Dat` are one class, and `rev.do(spec)` runs a dat through the ledger.** `Dat` now subclasses `Value` and carries the folder codec (the manifest encoding, the art-store parts, `decode`, `sealed_at_path`, `kind_ok`, `spec_kind`) that the ledger's separate `Dat` held; that class is removed, and `dvc_dat.ledger.Dat` is `dvc_dat.Dat`. A dat made by `Dat.create`/`Dat.do` seals with no subclass once saved (`dat.seal(t, name="table/12")`; an open dat is `ValueError` naming `dat.save()`), loads back with `get_spec()`, `get_results()` and its files, and is found by `values(kind=Dat)`: its `db/value` kind is its `dat.kind`, and its preds default to the spec's scalar `dat.kwargs` and the results' scalar top-level entries (`@ledger_class(preds=...)` adds names). `Dat(path)` is the dat already in a folder. `rev.do(target, **kwargs)` is `Dat.do` memoised: the question is the expanded spec without `dat.name`, the code the run function's module (`db/fn` its dotted name, `db/returns` the dat's class), a hit the sealed dat at its name, a miss created, run and sealed; a `@ledger_fn` target is `TypeError`. In a ledger project `just run specs.table12` is `rev.do` and prints `ran`/`hit`; a spec with `command: true` mounted from a folder is `just table12`. The q-dats and q-cli sheets drop `TableDat` and `table_dat.py` for `table12_dat.seal(t)` and `L.at().do("specs.table12")`.

## 2.27.0 — 2026-10-25

- **The version clock is per package at `db/repo/<repo>/<package>`, the commit per repo at `db/repo/<repo>`.** Every subject the ledger writes itself lives under `db/`, and now the code clocks do too. A clean seal reads `db/repo/<repo>/<package> version` for the package whose `__version__` the run's code declared (the new read-only `Code.package`: the mount prefix for mounted code, the top-level package for installed code, `None` when the version came from a commit or the hash): absent or lower, it adds the version; equal, nothing; higher, a warning naming that subject. It adds `db/repo/<repo> commit` whenever the clean run's commit differs from the row, so the commit follows the latest clean run of any package in the repo. Two versioned packages in one checkout keep two clocks and no longer warn about each other. `clean=True` and `NotClean` read and name `db/repo/<repo>`. A warning raised while sealing in the sandboxed worker now reaches the caller as a `warnings.warn`, not only the worker's stderr. `SourceBump` gains `package`, the dotted root whose `__version__` it edited. The dependency item keeps its label `code/<repo>` and its 8-hex commit. **Removed, no alias:** the `code/<repo>` subject; nothing writes or reads it, and `bump` refuses `db/repo/` subjects instead, naming both new subjects. The sheets read the new subjects (q-cli and ledger-just `just history db/repo/<repo>/<package>`; ledger-dats, demo-etl, q-dats, q-triples, ledger-triples); q-values drops its shared-clock warning and prints both packages' clocks.

## 2.26.0 — 2026-10-25

- **`bump_source` edits the source `__version__`; a clean seal moves the `code/<repo>` clock.** A code version lives in its source: the new `bump_source(module, part="patch", *, confirm=None) -> SourceBump`, exported from `dvc_dat.ledger` with `SourceBump(module, old, new, path, repo)`, rewrites the one `__version__ = "X.Y.Z"` line innermost on the module's dotted path (the module's file, then each enclosing package's `__init__.py`; a mount root declaring its own wins), `minor`/`major` behind `confirm`, and never commits or touches a ledger. The `code/<repo>` `version` and `commit` rows are now the version runs were exposed to: a seal involving a function (a run's memo entry, a hand seal with an `Fn` dep) whose `Code.version` is plain `MAJOR.MINOR.PATCH` adds both when the row is absent or lower, writes nothing when equal, and warns when the row is higher. A declared version counts only from a clean checkout: with modified tracked files `Code.version` is `<commit 8>+dirty` (mounted and installed), so a dirty run never moves the clock. **Removed, no alias:** `bump`'s `code/` form; `bump(t, "code/<repo>")` is `TypeError` naming `just bump <module>`. The `just bump` recipe takes a module (`just bump mymodule` prints the edit and a `git commit` hint), `db` (the release) or a slashed clock subject; the `code` shorthand is gone. The demo packages (`demo_game`, `demo_game.etl`, `comfort`, the sheets' `mymodule`) declare `__version__ = "0.1.0"`; demo-etl, ledger-dats, q-dats and q-cli Setup drop their clock-starting bumps and print the clock the first run wrote; q-cli Releasing and ledger-just show `just bump`, a commit, a run and `just history code/<repo>`; ledger-dats shows the dirty rule; ledger-triples' refusal cell is the new `TypeError`; q-triples runs a function to write the clock; q-values notes the shared-clock warning for its two packages in one checkout.

## 2.25.0 — 2026-10-25

- **`t.previous_rev` under `lock=` replaces `t.base`; the read-then-write helpers refuse an unlocked body.** A transaction has a revision's read operators through `t.previous_rev`, bound to the previous revision: the top as it stands while the write lock holds. It exists only under `lock=`, since an unlocked transaction has no well-defined previous revision; unlocked, reading it raises the new `Unlocked(LedgerError, RuntimeError)`, exported from `dvc_dat.ledger`. `bump`, the record write `t[s] = {...}`, `del t[s, p]` and `del t[s]` read through it, so unlocked they raise `Unlocked` and write nothing. `t[s, p] = o`, `t.add`, `t.remove` and `v.seal(t)` need no lock (declarations and seal checks read a snapshot taken at open). **Removed, no alias:** `Transaction.base`. Every demo transaction that bumps, writes a record or deletes takes `lock=10` (demo-etl, ledger-dats, ledger-just and its `ledger_recipes.py` bump recipe, ledger-triples, ledger-values, q-just, q-triples); ledger-triples and q-triples teach the lock: a body reads a record through `t.previous_rev`, adds an official and writes it back, the unlocked read is refused with `Unlocked`, and `t[s, p] = o` and `t.add` run unlocked.

## 2.24.0 — 2026-10-25

- **The snapshot owns identity; a fn is a name inside its `Code`.** `Code` gets `hash` and `subject`: its `encode()` is the identity, the canonical `{"modules": relpath -> sha256, "mounts": <mounts hash or null>}`, `hash` its sha256 and `subject` `db/code/<16 hex>`, the same 16 hex the memo key carried as `db/fn/<name>/<16 hex>` (equal whenever the module set is the same: a sandboxed run's, and installed code whose package sits at its checkout's root). `version`, `commit`, `lock`, `sandboxed` and `mounts` describe it and are not hashed; the `#hash8` version fallback is `#` + 8 hex of `code.hash`. **Removed, no alias:** `Fn.subject` and `Fn.sha`; a function has `name` and `code`. **Memo layout:** an entry keeps `db/fn` (the dotted name), `db/keys`, `db/value`, `db/deps/*`, plus `db/returns` (moved from the fn item); the code item is `db/code/<16 hex>` with `db/modules` and `db/mounts`, written once and shared by every function and result in that snapshot (the `db/name`, `db/module`, `db/sha` rows are gone). **Dependencies:** `code: db/code/<16 hex>` and `fn: <dotted name>` replace `fn: db/fn/<name>/<16 hex>`; `code/<repo>` is unchanged; `matches` re-hashes the `code` item for the function `fn` names. An `Fn` dep of a hand seal writes both rows; a seal record holds `{"fn", "code", "rows"}`. Entries saved before 2.24 name `db/fn/…` and miss once. Print forms unchanged. q-values prints `dependencies["code"]` and `dependencies["fn"]`; ledger-values, ledger-dats, q-dats and demo-etl read the `code` item.

## 2.23.0 — 2026-10-24

- **`fn.code`: a fn says its code's version and whether it is boxed.** Every `Fn` carries `code`, a `Code(Value)` computed at `load_fn` (not written to the ledger): named `<unit>@<version>`, the unit the mount prefix for mounted code (`plane`) or the top-level package for installed code (`geometry`); read-only `sandboxed`, `version`, `modules`, `mounts`, `commit`, `lock` (the blob id of the checkout's `uv.lock`). The version is read as a module attribute after import: mounted, the root package's `__version__` (imported in a forked worker child), else the last commit touching the loaded files (8 hex, `+dirty`), else `#` + 8 hex of `fn.sha`; installed, `__version__`, else the distribution's version, else the checkout's commit (`+dirty`), else `#sha8`. `str(fn)` is `plane.measure.length@2.7.1`, `repr(fn)` `<Fn plane.measure.length@2.7.1>`, `repr(fn.code)` `<Code plane@2.7.1>`. **Removed:** `Fn.mode` and the `db/mode` row (the `db/mounts` row, `none` or the mounts hash, already says it). **Renamed:** the environment test seam `dvc_dat.ledger.Code` (one repo's checkout) is `Checkout`, freeing `Code`. `fn.sha`, `fn.subject`, memo keys and dependencies are unchanged. q-values prints both fns and their code; ledger-values, ledger-dats and demo-etl drop `mode`.

## 2.22.1 — 2026-10-24

- **print forms: `<Type label>` repr, bare label str, `#hash8` for unnamed.** The label is the name at the head, else `#` + the hash's first 8 hex (was the bare 8 hex). A saved value reprs `<Video video/G1>` / `<Video #2db69ce1>`; one sealed locally `<Clip sealed #2db69ce1>` (was `<Clip sealed, saved nowhere>`); a draft `<Clip draft>` (was `<Clip unsealed>`; a draft `Value.Blob` was `Value.Blob(obj)`). A `Ref` reprs `<Ref video/G1>` / `<Ref #2db69ce1>`, an unresolved one included (was the bare name, or `ref:cls:hash8`). A `Fn` reprs `<Fn clips.clip @bab09325>`, `@` + the first 8 hex of the hash ending its `db/fn/<name>/<hash>` subject. `str` is the bare label (`video/G1`, `#2db69ce1`, `clips.clip`; a draft has none and prints its repr). `display_name` and `Ref.name` return the new label; `bump`'s alias refusal names `#hash8`. Demos re-executed; the ledger-just recipes print `#hash8` too.

## 2.22.0 — 2026-10-24

- **`seal=` replaces `memo=` on a run.** `Fn.__call__(*, seal=…, clean, path, kwargs, **keys)` and `Rev.run(name, *, seal=…, clean, **keys)`: the value of `seal` is where the result goes. `"get"`: the saved result or `None`, never runs (was `memo="get"`). `False`: run, keep nothing, the trace on the result (was `memo=False`). `True`: run and seal locally, off the ledger (new). A `Ledger`, by default the one the function was loaded from: the memo hit, else run and save the memo entry in a transaction of its own (was `memo=True`). An open `Transaction`: the same, saved into it atomically with whatever else it writes (new). Another ledger or any other value is `ValueError`. `memo` is no longer a control option, with no alias: a call passing `memo=` binds it as a key. `kwargs=` still carries a key named `seal`.
- **`v.seal(x)` takes the same `x`.** `v.seal()` is `v.seal(True)`; `v.seal(t, name=…)` and `v.seal(L)` save; `v.seal(False)` and `v.seal("get")` are `TypeError`.
- **A draft keeps its provenance.** Every run attaches its trace (fn, keys, `code/<repo>`, platform, every read) to its result at every level, and the seal record of a `seal=True` result carries it. Saving a draft or a locally sealed result later writes the full memo entry (`db/fn`, `db/keys`, `db/deps/*`), so the next identical call hits; before, a hand seal of a `memo=False` result recorded only code and platform and was no memo entry. A late save of an unsandboxed result checks the code: not run dirty, and the checkout clean at the trace's commit, else `NotEvaluated`. A hand-built value seals as before.
- `do.py`'s `just run` asks `fn(seal="get", …)` first. Demos (q-values, ledger-values, ledger-just) and the Ledger page use `seal=`; q-values keeps its draft with `.seal(t, name=…)` instead of re-running.

## 2.21.0 — 2026-10-23

- **`Value.dependencies` replaces `Value.trace`.** The mapping of what producing a value read is `v.dependencies`, its type `Value.Dependencies`, and its rows `db/deps/<item>` (were `db/trace/<item>`). "Trace" stays the verb: a recording `Rev` traces reads into the dependencies; `UntracedRead` and `dvc_dat.ledger.trace` keep their names. No alias for the old names.
- **The unsandboxed mode is named `unsandboxed`.** `Fn.mode`, the `db/mode` row and provenance read `unsandboxed` / `eval:unsandboxed` (were `base` / `eval:base`).
- **The `code/<repo>` dependency item is the commit alone:** `<commit8>`, was `<version>+<commit8>`; the version stays readable from the `code/<repo>` rows at the revision. `code_token(env_commit)` takes the commit only.
- Entries sealed before 2.21 carry `db/trace/` rows and old tokens, so a lookup no longer finds them: they recompute once.

## 2.20.0 — 2026-10-22

- **`Rev.run` is the ledger's evaluation verb, matching `just run`.** `rev.run(name, /, *, memo=True, clean=False, **keys)` is `rev.eval` renamed, same behaviour and signature: the API form of `just run NAME KEY=VALUE`. `rev.eval` remains a deprecated alias that warns (`DeprecationWarning`) and forwards; it goes at the next major. Docs, demos and tests use `run`. Stored names are unchanged: trace items stay `eval:<name>{keys}` and provenance `eval:base` / `eval:sandbox`, so every sealed entry still hits.

## 2.19.1 — 2026-10-21

- **With a `ledger:` line, `just run` runs through the ledger**. `x TARGET k=v …` is `rev.eval` of the ledger function TARGET names: a dotted function, a mounted name, or a spec file (`.yaml`/`.json`) whose `main` names it, the line's keys over the file's (`--set`/`--json` update a spec's). Found if computed before from the same inputs by the same code, else run and sealed; it prints `hit` or `ran`, the value and its preds. `alias=NAME` names the result (`path=`). A target that is not a ledger function is refused, positional arguments too; without a `ledger:` line nothing changes. `.datconfig.yaml` accepts the ledger's keys `ledger:` and `mounts:` (a ledger project's config was refused by `DatManager.load_dat_config`).
- **`@command` and `.dat/targets.just`**. `from dvc_dat.just import command`; `@command(args="k=…", help="…")` marks a function a command (a spec by `command: true` or `command: {args, help}`), `args` at most 24 characters and `help` one or two lines of at most 56, else `ValueError` at import. A justfile holding `import? '.dat/targets.just'` gets one recipe per mounted command, written beside `.datconfig.yaml` by `run` when the file is older than the config, the justfile or a mounted source; `just NAME k=v` is `just run TARGET k=v`, listed by `just --list` in group `run` with its args and help. A name the justfile already has is skipped and said so on stderr. The `run` recipe now also exports `DAT_JUSTFILE`. The sandbox's warm server preloads `dvc_dat.just`, so a mounted module may carry `@command`.
- **ledger-just runs through `just run`.** The demo justfile drops its `eval` and `run` recipes and is imported by the demo project's justfile beside `dvc_dat.just`; `just run demo_game.game.cut …`, `just run model-G1.yaml alias=model/prod` (its `main` now `demo_game.etl.model.train`) and `just train game=G1` (a hit) replace them. `demo_game.etl.model.train` carries `@command`; `demo_game/demo_main.py` mounts it.

## 2.19.0 — 2026-10-21

- **`just run` is the one way to run; `x` is its sugar; `dat` is gone**. `dvc_dat/dvc_dat.just` (shipped in the package) holds the recipes `run` (the old `bin/dat` bootstrap: the `.datconfig.yaml` walk, `$DAT_RUN` / `run:` / `.venv` / `python3`, `DAT_CLI_CONFIG`, the config folder on `PYTHONPATH`, exit 3 with no config) and `mounts` (`--list`); a project's justfile imports it. `bin/x` is `exec just run "$@"`. `bin/dat` and the `dat` console script are removed; `python -m dvc_dat` remains the library's own command line. Error lines start `run:`.
- **A sandboxed lookup compares the modules' bytes as they are now**. A lookup no longer re-hashes mounted modules at the rev's `code/<repo>` commit, so editing a loaded module, committed or not, recomputes with no `bump`. `demo-etl`'s "Changing one stage's code" drops its `bump`: binning 0, cumulative 0, podium 1.
- **A value has one name; `path=` gives it**. `Value.name` is the value's one alias, relative to the data folder (`<art store>/dats`), not part of its hash: `Value(name=...)` (and `Pickled(obj, name=...)`, `Table`, `Dat`) names it at its save, assigning `v.name` on a saved value moves it. Naming retracts the value's other names and moves the name off any value it named. A value prints as its name, else a hash prefix (superseding A25's shortest alias). `eval`'s `path=` is a control option, never hashed: relative, the result's name, a `Dat`'s folder rebuilt there as a view (hardlinks into the store), and a hit asked for under a new name takes it; absolute, the folder is made there and nothing is named. A function that builds a folder declares `path: Path` (replacing `work`); with no `path=`, its `Dat` result is named by that parameter's default as a path template expanded with the keys, else `anonymous/Dat{unique}`. The sandbox's messages say "path folder".
- **`kwargs=` and exactly four control options**. `memo=`, `clean=`, `path=`, `kwargs=` are the control options of `Fn.__call__` and `rev.eval`; `f(kwargs={...})` passes the whole key set, so a function may declare a key named like a control option; inline keys beside `kwargs=` are `TypeError`.
- **A dat's spec stores its path template, never the path it expanded to**. `DatManager.create` keeps `dat.name` as given (`path`, else the spec's own; a constant path is its own template); the folder is the dat's name (`get_path_name()`).
- **A sandboxed entry is keyed on exactly the modules it loaded.** Its `fn` item holds every module the run loaded, third-party ones included: a mounted module (with the static import closure) by the bytes of its file as read, a module of an installed distribution as `dist:<name>` → `<version>:<sha256 of its RECORD>`, any other (the standard library, an editable source) as `py:<path>` → the file's sha256. A lookup re-hashes exactly those, so one changed byte in a loaded module is a different value and an edit to a module the run never loaded moves nothing. The whole-`uv.lock` trace item is gone from every trace (base, sandbox, hand seal), and `Env` has no `lock` (`Env(code, platform, mounts=None)`).
- **A fresh process per sandboxed call.** One warm `python -I` server per environment, holding only the ledger's machinery (no mounted module, no CUDA), forks a child for each call; nothing a body loaded or changed outlives it. This replaces the warm per-mount worker and its per-call purge of mounted modules.
- **A sandboxed miss runs at HEAD, clean or dirty**. `clean=True` on `Fn.__call__` and `rev.eval` asks for a clean checkout at the commit the rev's `code/<repo>` row names, in either mode, checked before the lookup, else `NotClean`, a new `NotEvaluated` subclass. Base mode keeps its gate: a miss needs a clean checkout. `clean` is reserved and never a key.

## 2.18.1 — 2026-10-21

- **A sandboxed body's first traced read works in a fresh worker.** With dvc-dat installed editable, a body whose first read was `rev.all` (or any read that first imports `dvc_dat.ledger.trace`) failed with `ModuleNotFoundError`: the read guard refused the import system's listing of the editable source folder. The worker now imports `trace` before the guard goes up.
- **`demo-etl` is the ETL chain on the ledger.** A dataset per game, a game set as rows, a binning per game, a cumulative binning built recursively, and a podium; each section changes one thing (a game added, a game replaced, a game's data, one stage's code) and counts what ran. The hand-made gamey/trial/metrics kinds it replaces (`demo_kinds/etl.py`) are removed.

## 2.18.0 — 2026-10-21

- **Renumbered: 3.0.0 through 6.3.0 were all the ledger build-out of 2.x.** Those releases were cut as four majors in two weeks while one refactor reshaped the ledger; none made DAT a different thing. Their tags are renamed below and point at the same commits; no history was rewritten. Each commit's own `__version__` and changelog text still say the old number. A lock that pins an old tag with its commit (`rev=v6.3.0#<sha>`) still installs, because the installer fetches by commit. The changelog sections 5.1.0, 5.2.0 and 6.0.0 were never tagged.

| Published tag | Now |
|---|---|
| v3.0.0 | v2.18.0-rc.1 |
| v3.0.1 | v2.18.0-rc.2 |
| v4.0.0 | v2.18.0-rc.3 |
| v5.0.0 | v2.18.0-rc.4 |
| v6.1.0 | v2.18.0-rc.5 |
| v6.2.0 | v2.18.0-rc.6 |
| v6.2.1 | v2.18.0-rc.7 |
| v6.3.0 | v2.18.0-rc.8 |

- **The ledger demo follows 2.18's API.** `doc/DAT Demos/ledger-just.py` runs first, then lists, then updates, with one sentence per verb, and seals values with `v.seal(t)`.
- **Docs match the code.** `load_artifact`, `DAT_FOLDERS`, the spec-format's dependency keys, and the ledger module pages were corrected against the source; version-history notes left the module pages and docstrings.

## 2.18.0-rc.8 (published as 6.3.0) — 2026-10-20

- **A seal persists.** Every `v.seal()`, kept or not, writes a seal
  record, `sealed/<entry>.json` in the kept folder (`$DAT_KEPT`, else
  `~/.cache/dvc-dat/kept`): hash, kind, time, a `Dat`'s folder
  (`path`), deps (`ref:` texts with subject, hash and name), provenance,
  preds, environment, `kept`, size. Until 6.2 the seal lived on the
  object, so only the sealing process could save it (a consumer that kept its
  own `<root>/.sealed/<name>.json` to bridge that can drop it).
- **`Dat.sealed_at_path(path, *, name=None)`** reopens the last seal of
  a folder in any later process; `v.seal(t)` on it saves exactly as
  the sealing process would have (same subject; `SealBroken` on a
  changed byte unless kept; the kept bytes when kept). `name=` is the
  alias it will be saved under: a value sealed with it as a dep before
  it is saved binds the dep through that name at its own save (refused
  until the name holds those bytes), as a `Ref` by that name would.
- **`keep=True` clones.** A kept part is a copy-on-write clone where the
  filesystem can (macOS APFS `clonefile`, Linux reflink `FICLONE`),
  else a streaming copy as before; never a hardlink. A clone costs no
  disk and an in-place edit of the source never reaches it, so
  `keep=True` is free on the laptop: measured, a 1 GiB file kept on
  APFS by clone, free space unchanged within noise, the kept bytes
  unchanged after the source is edited in place
  (`tests/ledger/test_seal_record.py`). `place(..., clone_ok=True)`
  and `store.clone(src, dest)` are the mechanism.
- **`just sealed`** lists every seal never saved, kept or not (`kept`
  marks the kept ones); `purge` drops records, then blobs no record
  names (older than an hour, as before). A save drops its record at
  commit; a new unkept seal of a folder replaces that folder's unkept
  records. `Kept.put` is now `Kept.seal(record, data=None, parts=())`;
  `Kept.for_path(path)` is the latest record of a folder.
- **The loaded-value cache rechecks a `Dat`'s folder.** `Ref.load`
  hands back a cached `Dat` only while its folder is still there and
  the same directory (device and inode); a folder moved or replaced
  since is loaded afresh.

## 2.18.0-rc.7 (published as 6.2.1) — 2026-10-20

- **A repo marks what is not code.** The dirty flag of `dat.code`
  (`_code_of`) and of the ledger's discovered `Code` reads `git status`
  over `CODE_PATHSPEC` — the whole tree less every path the repo's
  `.gitattributes` gives the `dat-noncode` attribute. With `doc/**
  dat-noncode`, an edit under `doc/` leaves the checkout clean, so a
  tool that rewrites docs no longer caps a run at `sealed` or refuses a
  `referenceable` demand; an edit to code still reads dirty. A repo with
  no such attribute reads as before.

## 2.18.0-rc.6 (published as 6.2.0) — 2026-10-20

- **A `Dat` streams.** `Value._parts()` yields `(sha256, source)`, the
  source a `Path` or a zero-arg opener; a `Dat` hashes each file in
  1 MiB blocks and caches the per-file hashes (keyed by size, mtime,
  inode), so no file is held in memory whole. `ArtStore.put_path(source,
  h)` hardlinks a part on the same filesystem, else streams a checked
  copy to a temp name and renames; `get_to(h, dest)` places one back the
  same way; `exists(h)`; `put(bytes)` stays for small values. A save
  stores one value and one part at a time, checking only the encoding
  (the manifest) for determinism; `v.seal(keep=True)` streams the parts
  into the kept cache as copies (an in-place write to the source cannot
  reach them), and the save hardlinks the kept blobs into the art
  store. Measured: a 2 GB three-file folder seals with `keep=True` and
  saves to a SQLite ledger with 3.8 MB of RSS growth
  (`tests/ledger/test_stream.py`, `DAT_SLOW=1`). The files of a saved
  or loaded `Dat` share inodes with the store: seal a new folder, never
  edit one in place.
- **`decode(data, store, *, name=None)`.** `Ref.load` passes the alias
  it was made by to a `decode` that accepts `name=`; a `Dat` loaded by
  a name materialises under `art/dats/<name>/` (replaced when the alias
  now names other content), by its subject under `art/dats/<16 hex>/`.
- **`Dat.kind_ok(kind)`**, a classmethod: the load's `_spec_` kind
  check asks it (default: the class's dotted or bare name), so a
  subclass can accept another library's `dat.kind`.
- **`DAT_WORK`** names where an eval's `work` folders are made (default
  `~/.cache/dvc-dat/work`), so a GB-scale result is built on the
  filesystem it is saved to.
- **Every transaction is stamped `db/time`.** `time=` is gone: passing
  it is `TypeError` naming the change. Callers drop the keyword
- **A `code/<repo>` commit row no longer gates a base eval**. The row pins what the version means; a clean checkout
  at any commit evaluates, its trace token is `<row version>+<the
  environment's commit8>`, and the hit test compares the environment's
  commit, as it did with no row, so an entry holds at the commit it ran
  at. Fix in `code_token`: a hand seal at a later commit recorded the
  row's commit (false provenance). A sandboxed eval keeps the gate (its
  `fn` hashes modules at the row's commit).

## 2.18.0-rc.5 (published as 6.1.0) — 2026-10-20

- **`v.seal()` seals without a ledger; `v.seal(t)` saves it later.**
  With no target the seal freezes the preds and records the bytes'
  hash, deps, provenance, environment and time (`sealed_at`), writing
  nothing; `subject` stays `None`. A later `v.seal(t)` or `v.seal(L)`
  saves that state (the trace carries the seal's environment, a
  `db/sealed-at` row the time) and refuses with `SealBroken` when the
  bytes changed. `v.seal(keep=True)` copies the bytes into the kept
  cache (`$DAT_KEPT`, else `~/.cache/dvc-dat/kept`), so the source may
  change; `just sealed` lists what is kept and never saved, `just
  sealed purge [older=14d]` drops it.
- `sealed` now means identity fixed; "in the ledger" is `subject is not
  None`. Every check that meant the latter reads `subject`.

## 6.0.0 (never tagged; within 2.18.0-rc) — 2026-10-20

- **`v.seal(t)` replaces `t.add_value(v)`; `t.add_value` is gone.**
  Same arguments (`deps`, `alias`, `provenance`), same subject, same
  refusals. `v.seal(L)` given a ledger opens and commits a one-value
  transaction of its own (`by=` names the writer; default the
  provenance, else `seal`); `v.seal(t)` joins a transaction already
  open. Breaking: every `add_value` caller moves.

## 5.2.0 (never tagged; within 2.18.0-rc) — 2026-10-19

- **`Ledger.close()`; a `Ledger` is a context manager.** Closes every
  reader connection the handle opened, in every thread (`Store.close()`
  on both stores); a later read reopens. Postgres handles no longer hold
  their connections until process exit.
- **Fix: `lock=` on Postgres.** The alarm interrupting a read in the
  body left that thread's reader connection mid-statement, so every
  later read failed ("another command is already in progress") and
  load workers died; the interrupted connection is now dropped. The
  base revision is read before the body's clock starts, and a failure
  there releases the lock.
- **Load numbers for Postgres and a floor.** The load harness
  takes a Postgres DSN; `tests/load/test_threshold.py` (`DAT_LOAD=1`)
  fails on any invariant failure or 4-process tx/s under half the
  recorded value; numbers in `doc/DAT Modules/ledger/store.md`
  § Measured.

## 5.1.0 (never tagged; within 2.18.0-rc) — 2026-10-19

- **A Postgres store behind the same ledger API.** `Ledger(dsn)`,
  `DAT_LEDGER` or `.datconfig.yaml` `ledger:` naming
  `postgresql://…?art=<folder>` opens a ledger whose quads live in
  Postgres (one per schema; `options=-csearch_path%3D<schema>`) and whose
  art store stays the folder `art` names. Same rows, fold and tests as
  SQLite. Needs `pip install 'dvc_dat[pg]'` (psycopg 3). Differences:
  Postgres text cannot hold NUL, so a row carrying `\x00` is refused.
  The store interface is named (`Store`, `Writer`); the SQLite one is
  `SqliteStore`.

## 2.18.0-rc.4 (published as 5.0.0) — 2026-10-18

- **The ledger rebuilt to the value-space design; the 4.0 ledger
  is removed** (`Ledger.open`, `assign`, `last`, `objects`, `SqliteLedger`,
  the shelf and its artifact types). One constructor, `Ledger(path=None, *,
  create=False)`: a path, or the nearest `.datconfig.yaml` `ledger:` key, and
  nothing is made without `create=True`. Every fact is a quad
  `(rev, subject, predicate, object)`; `L.transaction(by=…)` writes one
  revision, `L.at(…)` returns a `Rev` every read goes through (`[]`, `get`,
  `all`, `asserted`, `rows`, `values`/`value`/`refs`/`select`). Values
  (`Value`, `Pickled`, `Table`, `Dat`, `@ledger_class(preds=…)`) are stored by
  content via `t.add_value`, named by alias, read back by `Ref(rev, name)`.
  Functions are `@ledger_fn`, resolved at a rev by `load_fn`; `rev.eval(name,
  **keys)` answers from the memo or runs and seals (`memo=False` runs
  regardless, `memo="get"` only looks). A function under a
  `db/mount/<prefix>` runs sandboxed in a worker, its reads traced and its
  writes confined; `bump` versions clocks. A new ledger's
  `db/format` is `dvc-dat-ledger/1`. Docs: `doc/DAT Architecture.md`,
  `doc/DAT Modules/ledger/`, the four `doc/DAT Demos/ledger-*` notebooks.
- **Python 3.11 is the floor; 3.8–3.10 dropped.** `requires-python = ">=3.11"`;
  CI runs 3.11 and 3.14.
- The docs live in `doc/` (was `docs/`), the demo notebooks in `doc/DAT Demos/`
  (was `examples/`), each a jupytext pair; a `justfile` (`test`, `demo`, `docs`).

## 2.18.0-rc.3 (published as 4.0.0) — 2026-10-16

- **Ledger: a transaction is stamped with a UTC timestamp, not a day.** The
  row is `tx/<rev> time`, ISO 8601 to the microsecond; `Ledger.time(rev)`
  returns an aware UTC `datetime`. `Ledger.date(rev)` and the `tx/<rev> date`
  row are gone (major: a public accessor removed). A ledger written by 3.x
  keeps its `date` rows and `time(rev)` reads them as that day at 00:00 UTC.
  A day threw away when a write happened.

## 2.18.0-rc.2 (published as 3.0.1) — 2026-10-06

- Fix: `_hash_dat` given a `pathlib.Path` hashed `run/` in (the top-level
  check compared a `Path` with `os.walk`'s `str`) and returned a wrong hash
  with no error; found by a consumer's first verify on a real machine. `verify()` and
  the saves always passed a `str` and were right.

## 2.18.0-rc.1 (published as 3.0.0) — 2026-10-06

**A dat is its functional content; the run that made it is a sub-dat
inside it, outside the hash** ("the
spec is the logical recipe; the run is procedural by nature"). A major:
`_result_.yaml` loses the run's keys.

- **`run/`**, a sub-dat every `execute` makes fresh inside the dat: its
  results hold `dat.run_at`, `dat.run_time`, `dat.host`, `dat.pid`,
  `dat.code` and `dat.content` (the `dat.sha256` the run sealed); its
  `work/` is the run's scratch and the working directory while the code
  runs. `dat.run` is the sub-dat, `None` for a dat filled by hand. A rolling
  dat's `run/` is replaced each time it runs. A run has no hash of its own
  and reads `dat.standing: sealed` once finished.
- **`dat.sha256` is the content hash**: `run/` left out, and `dat.name`
  left out of `_spec_.yaml`, which is hashed as its sorted-key dump. Two
  runs of one recipe hash the same when the code is functional, wherever and
  whenever they ran; a dat that differs from its twin wrote something
  undeclared. `dat.hash: functional` in `_result_.yaml` marks the rule; a
  file written before 3.0 carries no mark and keeps hashing by the 2.x rule,
  so every existing dat still verifies and the index holds.
- **`_result_.yaml` no longer holds `dat.run_at`, `dat.run_time` or
  `dat.code`** — read them from `dat.run.get_results()`. The seal still caps
  standing at `sealed` on dirty or uncheckouted code, read from the run.
- `Dat.copy(name, run=False)` copies the content only. A `DatContainer`
  does not list its dats' runs. `verify()` is unmoved by a rename or by
  anything under `run/`.

## 2.17.0 — 2026-09-28

**`dvc_dat.ledger`: the ledger beside the dat** (a dat is
space, the ledger is time). A generic ledger core. New subpackage; nothing existing changes.

- One append-only table of events `(added, rev, subject, predicate, object)`,
  one rev per transaction, the transaction's `by` and `date` as rows on
  `tx/<rev>`; every read a function of a rev.
- `Ledger`: `add`, `remove`, `transaction(by=)`, `rev()`,
  `query(s, p, o, rev=as-of, tx=one transaction)`; derived `assign` (was
  `set`), `held`, `history`, `last`, `objects`, `subjects(p, o)`, `get_spec`,
  `set_spec`, `exists`, `date`; `save`/`load`/`ref` for artifacts;
  `Ledger.open(profile)` from a `ledger.profile.yaml` or `DAT_LEDGER`;
  static `encode`/`decode`.
- Typed values by prefix (`str:` `json:` `blob:` `dat:` `art:<type>:` `node:`);
  `Ref` as plain data; artifact types `json`, `file`, `ckpt`, `video`, and any
  `Artifact` subclass with a `token`.
- SQLite backend (`SqliteLedger`, over the shared `SqlLedger` base) with a
  write-once content-addressed shelf and the `whereabouts` table; other
  backends by dotted class name in the profile.
- `docs/ledger.md`; `examples/ledger_walkthrough.ipynb`, run by the tests.

## 2.16.0 — 2026-09-24

**`{…}` references call functions** (for
a `meta` module — commit, branch, version, time — straight from templates).

- `{mod.fn}` whose dotted name resolves to a function or method is called
  with no arguments, and its value is what expands. A mounted function
  counts; a class or a callable object does not, so a proxy like an
  `asset` object still answers `{asset.ocr}` with its string.
- `{mod.fn(1, "x", key=2)}` calls it with Python literals only.
- Changed: `expand("{os.path.join}")` used to return the function; it now
  calls it. A reference that should stay an object needs to be a class or a
  value.

## 2.15.0 — 2026-09-24

**Artifact verbs by their own names**. Breaking for a line
public only hours, so a minor.

- **`Dat.save_artifact(source, *, type=None, name=None, link=False)`** and
  **`Dat.load_artifact(name_or_urn)`** forward to the default world, beside
  `Dat.load`, `Dat.create` and `Dat.standing`: the manager can stay out of
  sight. `Dat.load` stays typed to dats; `dat.save()` still seals a dat.
- The manager's **`save` is now `save_artifact`**, with `type` and `name`
  keyword-only; **`load_artifact`** is new, and refuses a dat's name.
  `m.load` still takes either.

## 2.14.1 — 2026-09-24

- **The index is JSON**, `_index_.json`: every save reads and rewrites it,
  and at 15 000 keys YAML took 1.5 s a save where JSON takes 0.01 s. A
  2.14.0 `_index_.yaml` is not read; `m.reindex()` builds the new one.

## 2.14.0 — 2026-09-24

**The store: one index, `dat.standing`, type at save**. Breaking for a line public only hours, so a minor.

- **`dat.standing`** replaces `dat.rolling`, `dat.referenceable`,
  `Dat.status` and `Dat.Status`: one key, `rolling | open | sealed |
  referenceable`, stamped by every save. A seal earns the least of its
  inputs (rolling counts as sealed), capped at sealed by dirty code. In a
  spec it is a demand: `rolling`, or `referenceable`, which replaces
  **`execute(dat, referenceable=True)`** (gone). `Dat.standing(name)` /
  `m.standing(name)` reads it from the files, `None` when absent. Files
  written before 2.14 read by the 2.13 rule.
- **`save(source, type=None, name=None, *, link=False)`**: `type` is a class
  or callable recorded as its dotted name, or that name as a string;
  `load` resolves it through `do.load` and calls it with the path.
  **`register_artifact` is gone** — mount a factory that cannot be
  imported and name it. The name is any relative path and carries no type;
  with none the artifact answers to its URN only. `save` returns the URN.
  The 2.13 call `save(path, "art:…")` is a `TypeError` saying so.
- **Dedupe**: stored bytes saved under a new name get that name as a second
  key, copying nothing; an equal hash with a different size is refused.
- **One index**, `_index_.yaml` in the artifact folder (`index:` config key,
  `DatManager(index=)`), keyed by every artifact name and every `sha256:`
  URN, dats included; locked and written by rename; `m.reindex()` rebuilds
  it. `load`, `load_path`, `exists`, `standing` take a name or a URN.
- **One namespace**: a dat name and an artifact name never coincide; a
  name both hold on disk is `ValueError`. The `art:<kind>/` rule is gone;
  `art:` names written before still load, the prefix stripped, and a
  dependency on one counts as an artifact.
- A world with the default config now writes `art/_index_.yaml` beside
  `data/` on its first save; ignore it where `data/` is ignored.

## 2.13.0 — 2026-09-24

**Provenance v2**. Breaking
for a line public only hours, so a minor.

- **Every save stamps `dat.sha256`** again; the save that counts seals. A save
  inside the dat's own run is a checkpoint written to disk, and the seal comes
  when the run returns; a save outside seals at once with `$MANUAL`.
- **`dat.rolling: true`** (spec): saved at will, runs again, never frozen.
- **`dat.referenceable`**, stamped at the seal: not rolling, clean committed
  code (runs only), every dependency referenceable. A rolling or
  unreferenceable input makes the run unreferenceable; an open one keeps it
  open. **`execute(dat, referenceable=True)`** makes each an error at the load
  and refuses dirty code.
- **`Dat.status(name)` / `m.status(name)`** → `Dat.Status.ABSENT | OPEN |
  SEALED | ROLLING`, from the files, nothing built. `dat.sealed` is gone.
- **The verifying load**: `load(name, verify=True)`, `load_path(..., verify=)`,
  `DatManager(verify=True)`, `verify:` in `.datconfig.yaml` — re-hash, and
  `ValueError` naming both hashes on a mismatch.
- **Public**: `m.roots(deps)`, `DatManager.code_of(fn)`, `Do.resolve(spec)`
  (was `_resolve_base`); `m.save(..., link=True)` hard-links the payload.
- A sealed file is one with `dat.run_time` or `$MANUAL` and no `unsealed`
  entry; without `dat.referenceable` it is not referenceable.

## 2.12.0 — 2026-09-23

**The seal**. Breaking for a line public
only hours, so a minor.

- **A run saves nothing.** `execute` records `run_at`, `run_time`, `code` and
  `dependencies` in the dat's results and leaves them in memory.
- **`dat.save()` seals the dat, once.** It writes `_result_.yaml` and stamps
  `dat.sha256`; a second `save()` is `RuntimeError`, and so is running a
  sealed dat (`do(dat)` with no arguments). A `save()` inside the dat's own
  run seals when the run returns, with the whole record. `dat.sealed` says
  which.
- **`create` writes no `_result_.yaml`**; a created dat is unsealed.
- **`$MANUAL`**: a dat sealed anywhere but inside its own run gets the
  dependency `$MANUAL: manual` — made or finished by hand, its dependencies
  incomplete.
- **`unsealed`**: loading a dat not yet sealed records it under that value,
  and the loading dat can then never be sealed: its `save()` writes the
  results with no hash and may be repeated.
- **Roots only**: at the seal, a dependency that another entry already lists
  among its own dependencies is dropped.
- A dat saved before 2.9 is unsealed (no longer hashed on load).
- `tests/do` put the repo ahead of any installed `dvc_dat`.

## 2.11.0 — 2026-09-23

Additive.

- **`DatManager.load_path(name) -> Path`**: a dat's folder or an artifact's
  payload, with nothing built — no factory runs — for heavy objects and for
  tools that read the file themselves. Recorded on the running dat like `load`.
- **`manager:` in `.datconfig.yaml`**: the dotted `DatManager` subclass that
  `load_dat_config` builds, and so the default world's class. The subclass's
  `CONFIG_KEYS` are extra keys the file may carry, handed to its constructor;
  any other unknown key is still an error.

## 2.10.0 — 2026-09-23

**Named list entries merge by name** (after measuring
real pipeline configs: every variant appends a stage, edits fields
inside one, or replaces the list). In `merge_dicts`, and so in `dat.base`,
two lists whose entries are all mappings with a `name` merge by name: a later
entry merges into its namesake, a new name appends in order, and
`{name: X, remove: true}` deletes X. Any other list is still replaced whole.
A spec that relied on a named list being replaced whole now merges; name
every entry it keeps, or remove the rest.

## 2.9.0 — 2026-09-23

**Every dat has a content hash** ("I don't think anything
should have a null content hash"). Additive for callers; every
`_result_.yaml` written from now on carries `dat.sha256`.

- **`dat.sha256`**, stamped by every `save()` — so by `create` and by every
  run: the sha256 over every file in the folder, `_result_.yaml` included,
  that file counted as its sorted-key dump with `dat.sha256` set to
  `excluded`.
- **`dat.verify() -> bool`**: the folder still hashes to its `dat.sha256`.
- **`dat.dependencies` entries for dats are hashes, never `null`**; a nested
  run is recorded by its final hash. A dat saved before 2.9 is hashed on load.
- `create` now writes `_result_.yaml` (holding the hash) for every dat.

## 2.8.0 — 2026-09-23

**The package exports four classes** ("everything truly is
contained inside of DAT, but if you want that shortcut you can easily do
it"). Breaking for every `from dvc_dat import do` and kin; shipped as a
minor per the rule above 2.2.0.

- `from dvc_dat import Dat, DatContainer, DatManager, Do` — and `__version__`
  — is the whole surface.
- **`Dat.do`** is the default world's runner and namespace. It returns the
  forwarder to `Dat.manager.do`, so `do = Dat.do` binds a shortcut that keeps
  following a later reassignment of `Dat.manager`.
- **`Dat.merge_dicts`** (beside `Dat.get` / `Dat.set`) and **`Dat.cli_main`**.
- `expand` / `expand_spec` are `Dat.manager.expand` / `expand_spec`.

| Gone | Instead |
| --- | --- |
| `from dvc_dat import do` / `dvc_dat.do(...)` | `do = Dat.do` / `Dat.do(...)` |
| `dvc_dat.cli_main()` | `Dat.cli_main()` |
| `dvc_dat.merge_dicts` | `Dat.merge_dicts` |
| `dvc_dat.expand`, `expand_spec` | `Dat.manager.expand`, `expand_spec` |

## 2.7.0 — 2026-09-23

**A word runs a dat; a flag asks `dat` about itself**.
Breaking for a command line using the bare verbs; shipped as a minor per the
rule above 2.2.0.

- `dat --list [PREFIX]`, `dat --info`, `dat --version`, `dat --help` are the
  commands that do not run a target. The bare `dat list`, `dat info` and
  `dat version` are gone.
- No reserved words: a first word is always a `TARGET`, so a target named
  `list`, `info` or `version` now runs from the shell.

## 2.6.0 — 2026-09-23

**`--json` reads like `--set`**. Breaking for a command line
that used the two-word form; shipped as a minor per the rule above 2.2.0.

- `--json DOTTED.KEY=JSON`, one pair per flag, repeatable, mixing freely with
  `--set` — was `--json DOTTED.KEY '<json>'`. A missing `=` is an error
  naming the form. Migration: `--json rules '[[2, 3]]'` → `--json rules='[[2, 3]]'` (the quotes are the shell's; the word `dat` sees is `rules=[[2, 3]]`).

## 2.5.0 — 2026-09-23

**The artifact folder sits beside the dat folders, never inside them** (with 2.4's default `art/` inside `data/`, a dat named `art/...`
and an artifact name collide). Breaking for a 2.4 caller that relied on the
default; shipped as a minor per the rule above 2.2.0.

- **Nesting is refused**: an `art_folder` inside a dat folder, or a dat
  folder inside it, is `ValueError`, from the constructor and from
  `load_dat_config`.
- **`load_dat_config` defaults `art_folder` to `art/` beside the config file**,
  a sibling of `data/` (was `art/` under the first dat folder).
- **`DatManager(dat_folders=[...])` with no `art_folder` holds no artifacts**:
  `save` and `art:` loads raise `RuntimeError` naming the missing folder.
  `dat info` prints `(none)`.

## 2.4.0 — 2026-09-23

**Artifacts and dependencies by capture, in DAT itself** (moved in
from a consumer). Additive: every 2.3 caller keeps working.

- **`DatManager.save(source, "art:<kind>/<rest>") -> "sha256:<hex>"`** copies
  a file or folder into the artifact folder, write-once, with a
  `_art_.yaml` sidecar (`kind`, `name`, `payload`, `sha256`, `saved_at`).
- **`DatManager.load("art:<kind>/<rest>")`** returns the artifact through the
  factory **`register_artifact(kind, factory)`** named — `factory(path)`, a
  class or a lambda — or a `Path` when none is registered. `exists` answers
  for `art:` names too.
- **`dat.dependencies`** in `_result_.yaml`: `execute` runs inside
  **`recording(dat)`**, so every `load` (and `save`) a run makes is recorded,
  name to hash (`null` for a dat without `dat.sha256`); `{}` when it loaded
  nothing. Nested runs record their own; the outer records the inner dat
  once. **`record_dependency(name, sha256=None)`** adds an entry by hand.
- **`DatManager(..., art_folder=None)`**; `.datconfig.yaml` gains
  `art_folder:` (default `art/` under the first dat folder) and the
  environment `DAT_ART_FOLDER`. `dat info` prints it.

## 2.3.0 — 2026-09-22

**The run and the class belong to the manager**.
Breaking for a caller of `DatManager.create` / `load`, and for code that
compares `dat.kind` to a bare name; shipped as a minor per the rule above
2.2.0.

- **`DatManager.execute(dat)`** is the run: `do(...)` calls it, and so does
  every `do(...)` a running function makes, so a `DatManager` subclass that
  overrides it wraps every run. It replaces the private `Do._run_dat`.
- **A run records its code**: `dat.code: {branch, commit, dirty}` in
  `_result_.yaml`, from the git checkout holding the source of the function
  `dat.do` names; nothing outside a checkout.
- **`dat.kind` is a dotted `module.qualname`** (`dvc_dat.core.Dat`,
  `mylab.runs.Run`), written by `create` and imported by `load`. An
  unimportable kind is `ImportError` and a non-`Dat` is `TypeError`; neither
  downgrades to `Dat`. A bare name on disk is still read the old way.
- **`manager.create(spec=None, *, path=None)`** and
  **`manager.load(name_or_path, *, cache_after_load=True)`** take no class;
  the spec decides. `load`'s ignored `cwd` is gone, from `Dat.load` too.
- **`Cls.load(name) -> Cls`** raises `TypeError` unless the dat is a `Cls`
  (was `ValueError` on a kind mismatch); **`Cls.create`** gives a spec with no
  kind `Cls`, and refuses a kind outside `Cls` before writing anything.
- `repr(dat)` is `<ClassName: name>`, not the spec's kind.

**One object: the manager**. A `DatManager`
owns its folders **and** its namespace, and it is the only thing a program
configures. 2.0 had inverted it — the `do` singleton held a `DataConfig`,
`configure()` built `Dat.manager`, and the storage code reached for the
global `do` — so a second `Do()` had mounts of its own but `Dat.create` of a
spec whose base was mounted only there failed.

- **`DatManager(*, dat_folders, do=None)`**: keyword-only, `dat_folders` a
  required list (a string is `TypeError`), searched in order by name, the
  first written to; nothing is read from disk. `do` is its only public
  attribute. Every manager carries a `Do` bound to it — its mounts, its
  `load`, its runner — and everything the manager does (a dotted spec,
  `dat.base`, `{}` expansion, path resolution) goes through it. `do=`
  adopts an existing namespace with its mounts. `dt` is mounted in every
  world.
- **`DatManager.load_dat_config(start=None, *, do=None)`**: a new manager from
  the `.datconfig.yaml` found walking up from `start` (a config file names
  itself); the file's folder goes first on `sys.path`.
- **`Dat.manager`** is a plain class attribute: filled on first read by
  `load_dat_config()`, replaced by assignment, shared by every subclass.
  Adopting the default `do` (`DatManager(..., do=dvc_dat.do)`) makes the new
  manager the default and keeps every mount.
- **`dvc_dat.do`** forwards to `Dat.manager.do`, whichever manager that is.
  A bare `Do()` mounts and loads; running in it before a manager adopts it
  is `RuntimeError`.
- **`DatManager.expand` / `expand_spec`**: dotted names through that
  manager's `do`; the module functions resolve through the default world.
- A dat remembers the manager that loaded it (`dat.manager`):
  `get_path_name`, `delete`, `copy`, `move` and `DatContainer.get_dats`
  work in a second world.

Removed, each with its replacement:

| Gone | Instead |
| --- | --- |
| `.dataconfig.yaml`, `.dataconfig.override.yaml` | `.datconfig.yaml`, `.datconfig.override.yaml` — rename the file |
| `DataConfig`, `DataConfig.new(cwd=X)` | `DatManager.load_dat_config(X)` |
| `DatManager(config)` | `DatManager(dat_folders=[...])` |
| `do.configure(X)` | `Dat.manager = DatManager.load_dat_config(X, do=dvc_dat.do)` |
| `do.config`, `manager.config`, `config.cwd` | none; `sys.path[0]` is the config folder |
| `manager.dat_folder`, `manager.dat_folders` | private; name dats, not folders |
| `DAT_CWD` | none; `load_dat_config(start)` |
| `load` of a path relative to the config folder | an absolute path, or a name under a dat folder |
| `cli_main(config=DataConfig)` | `cli_main(config=folder_or_file)` |

## 2.2.1 — 2026-09-22

- `Dat(spec)` raises a `TypeError` that names the two ways to get a dat:
  `Dat.create(spec=...)` makes one on disk, `Dat.load(path)` reads one. The
  constructor stays `(path, spec)` and writes nothing.

## 2.2.0 — 2026-09-22

Breaking, as a minor: 2.x was public for a few hours with one consumer, so the
API it settled on ships as 2.2 rather than a new major.
Tags `v3.0.0` and `v3.0.1`, briefly published the same day, are withdrawn;
this release is their content.

Breaking: public names removed or made private. Nothing is kept as an alias.

- **Removed** `Do.add_do_folder` and the do-folder fallback in `do.load`. A
  dotted name is a mounted name, else a plain Python import.
- **Removed** from `dvc_dat`'s exports: `do_argv` (now the private
  `dvc_dat.do._do_argv`) and the `load` alias of `Dat.load`.
- **Removed** `Dat.spec` (use `get_spec()`), `Dat.gets` / `Dat.sets` and the
  module functions `dotted_gets` / `dotted_sets`, and `Dat.get_path_tail` /
  `DatManager.get_path_tail`.
- **Made private** (leading underscore): `Do.fork_spec`,
  `Do.dat_from_template`, `Do.resolve_base`, `Do.get_base`,
  `Do.resolve_dat_folder`, the `Do` attributes `base_locations`,
  `base_objects` and `registered_values` (`do.config` stays public);
  `DatManager.prepare_dat_path`, `resolve_path`, `get_path_name` and
  `dat_cache` (`Dat.get_path_name()` stays public); `core.dotted_get` /
  `dotted_set`; `DataConfig.field_names` / `env_names`; `DataState`.
- **Built-in mounts** are `dt` (`dvc_dat.dat_tools`) and `dt.list`; the
  `dat_tools` and `dat_tools.list` mounts are gone, so `dat list` shows `dt`
  alone.
- The `dat` console script is `dvc_dat.do:cli_main`; `dvc_dat.__main__.main`
  is gone and `python -m dvc_dat` calls `cli_main()` directly. The docs now
  say plainly that the console script runs the library's own command line
  with no project mounts and never reads `run:`; only a copy of `bin/dat`
  execs `run:`.
- **Fix:** the mount clash check compares real paths, component by
  component. A package folder mounted at its own name through a symlink is
  no longer refused, and a sibling sharing a string prefix (`/x/configs2`
  beside a mounted `/x/configs`) no longer slips past.
- **Fix:** the documented variation recipe. A created dat's spec carries the
  folder it landed in as `dat.name`, so the 2.1 recipe raised
  `FileExistsError`; it is now
  `Dat.create(spec=merge_dicts(d.get_spec(), {"dat": {"target_exists": "increment"}, ...}))`,
  and a test runs the recipe from `docs/concepts.md` and
  `docs/spec-format.md` verbatim.
- **Examples:** one notebook, `examples/walkthrough.ipynb`, replaces the
  three 1.x notebooks; `standard_do_scripts/` and the 1.x example fixtures
  are gone; `tests/test_examples.py` runs the notebook.

### Migrating from 2.0 and 2.1

| 2.x | 3.0 |
|-----|-----|
| `do.add_do_folder(path)` | `do.mount(folder=path, at=...)` |
| `from dvc_dat import do_argv; do_argv(argv)` | `cli_main(argv)` |
| `from dvc_dat import load; load(name)` | `Dat.load(name)` |
| `dat.spec` | `dat.get_spec()` |
| `Dat.gets(src, "a.b", "c")` | `[Dat.get(src, "a.b"), Dat.get(src, "c")]` |
| `Dat.sets(src, "a.b=1")` | `Dat.set(src, "a.b", 1)` |
| `dotted_gets` / `dotted_sets` | `Dat.get` / `Dat.set`, one key each |
| `dat.get_path_tail()` | `os.path.basename(dat.get_path())` |
| `Dat.manager.get_path_tail(p)` | `os.path.basename(p)` |
| `do.resolve_base(spec)` | `Dat.create(spec=spec)` merges `dat.base` |
| `do.fork_spec` / `do.dat_from_template` | `do(template, *args, **kwargs)` |
| `do.get_base(name)` | `do.load(name)` |
| `do.resolve_dat_folder(name)` | `Dat.load(name).get_path()` |
| `do.base_locations` | `do.keys()` for the names |
| `do.base_objects` / `do.registered_values` | `do.load(name)` |
| `Dat.manager.prepare_dat_path` | `Dat.create(path=..., spec=...)` |
| `Dat.manager.resolve_path(name)` | `Dat.load(name).get_path()` |
| `Dat.manager.get_path_name(p)` | `Dat.load(p).get_path_name()` |
| `Dat.manager.dat_cache` | none: the cache is internal |
| `core.dotted_get` / `dotted_set` | `Dat.get` / `Dat.set` |
| `DataConfig.field_names()` | `[f.name for f in dataclasses.fields(DataConfig)]` |
| `DataConfig.env_names()` | `DAT_FOLDERS`, `DAT_RUN`, `DAT_CWD` |
| `DataState` | none: internal to `DatContainer` |
| `do.load("dat_tools.X")` / `dat_tools.list` | `dt.X` / `dt.list` |
| `dvc_dat.__main__:main` | `dvc_dat.do:cli_main` |

### Fixes found by the docs audit

- A value mount answers to the dotted paths inside it, as
  `docs/mount-commands.md` promised: after
  `do.mount(value={"pi": 3.14159}, at="constants")`, `do.load("constants.pi")`
  is `3.14159`. Before, only the exact mounted name resolved.
- `dat list PREFIX` matches names that start with `PREFIX`; it matched any
  name containing it.
- `Dat.load`'s not-found error names the config folder it searched, not the
  process's working directory.
- Docs: `spec-format.md` no longer contradicts itself on function-valued
  references; "sync folder" is gone from the docstrings.

## 2.1.0 — 2026-09-22

- **`do.mount` refuses a name that is also importable.** When a top-level
  name a mount would add (`at`'s first part, or each top-level entry of a
  folder mounted with no `at`) is a module or package Python can import from
  elsewhere, `mount` raises `ValueError` naming it. In 2.0 the mount silently
  shadowed the installed module inside `do.load`. A module mounted at its own
  name, or a package's own folder, is not a clash. A program that relied on
  shadowing must pick another `at`.
- A created dat's spec never changes, and there is no `fork` method: the
  recipe is `Dat.create(spec=merge_dicts(d.get_spec(), overrides))`,
  documented in `docs/concepts.md` (the overrides must carry
  `{"dat": {"target_exists": "increment"}}`; see 2.2.0).

## 2.0.2 — 2026-09-22

- `merge_dicts(*dicts)` is exported: the zipper merge `dat.base` uses, for a
  caller hydrating a spec by hand (`do.load` it, merge, `Dat.create`). Nested
  mappings merge key by key, later dicts win, and a list is replaced whole.

## 2.0.1 — 2026-09-22

- A folder mount answers to the dotted paths `docs/mount-commands.md` § folder
  promises: `at` prefixes the folder and a nested file answers to its path
  (`catalog.models.baseline`). In 2.0.0 the index held both but lookup tried
  only the first dotted part, so `at=` on a folder mount and every nested file
  were unreachable. A dat folder inside a mounted folder answers to
  `<path>._spec_`.

## 2.0.0 — 2026-09-21

- `do` configures itself on first use: `import dvc_dat` still reads no
  filesystem, but the first `do(...)`, `do.load(...)`, `Dat.load`,
  `Dat.create` or `Dat.manager` access discovers the nearest
  `.dataconfig.yaml` and installs it. `do.configure(source)` remains, for a
  config chosen by hand.
- **`.dataconfig.yaml` has two keys** — `dat_folders` (a folder, or a list:
  the first is where new dats are created, all are searched by name; replaces
  `local_prefix` + `extra_local_prefixes`) and `run` (the command a copy of
  `bin/dat` execs; replaces `python:`). `DAT_FOLDERS` and `DAT_RUN` in the
  environment override them. `Dat.manager.dat_folder` /
  `.dat_folders` replace `sync_folder` / `sync_folders`.
- **A spec on disk is a record.** `Dat.create` expands every `{}` once, with
  the same `now` and `unique` the folder got, and writes the result: `dat.name`
  is the folder the dat landed in, `{now}` is the moment it was made. Nothing
  is expanded on read; `get_spec(raw=)` is gone. A reference inside a longer
  string must be a string or a number; a whole-value reference is inlined as
  data, and a reference to a function or class is a `TypeError` at create.
  A fork from a `Dat` lands beside it (`target_exists: increment`), and
  `increment` on a name with no `{unique}` counts up `_2`, `_3` instead of
  looping.
- **`mount_commands` is gone from `.dataconfig.yaml`**; a file that still has
  it is an unknown-key error. The namespace is whatever the running program
  imported: `do.mount(...)` calls live in your own code, and for the shell
  `run:` names your program's main, which ends with `sys.exit(dat.cli_main())`
  when `DAT_CLI_CONFIG` is set (`cli_main(argv=None, *, config=None)` is new and
  exported; the bootstrap sets `DAT_CLI_CONFIG` — the config file it found — for the program
  it launches). `do.mount_all` is removed. With no mounts a
  dotted name is a Python name and nothing else; an empty `.dataconfig.yaml`
  is a complete config.
- The config's folder is the project's import root: it goes first on
  `sys.path` when the config installs, so the project's own modules resolve
  from any working directory, installed or not.

A dat's spec is now a complete, argumentless recipe for itself, and `do` is the
one runner and the one namespace. Breaking on every count below.

### The fork rule

- `do(template, *args, **kwargs)` no longer passes the arguments to the
  function. It updates the template's `dat` section — kwargs into `dat.kwargs`
  key by key, positional args **replacing** `dat.args` — writes that as the new
  dat's `_spec_.yaml`, and runs the new dat with no call-site arguments.
  1.x appended positional args and let keywords win over the spec's.
- `do(existing_dat)` re-runs a dat on disk as it is. `do(existing_dat, x=1)`
  forks a new dat from its spec and never rewrites the one on disk.
- Nothing about arguments is written to `_result_.yaml` any more; 1.x recorded
  `dat.args` and `dat.kwargs` there. The spec is the record.
- `_result_.yaml` holds what the function put in `dat.get_results()`, plus
  `dat.run_at` and `dat.run_time`.

### One `do`

- `Do` replaces `DoManager`, `SimpleMethodManager`, `DoProxy` and
  `create_do_manager`. `dvc_dat.do` is the one instance.
- `do.load` falls back to **static resolution**: the longest importable prefix
  of a dotted name is imported and the rest is `getattr`-ed, so an importable
  object needs no mount. Nothing found raises Python's own `ImportError` /
  `AttributeError` / `KeyError` unless `default=` is given.
- `do.name_of(obj)` returns the dotted name `do.load` takes back to it.
- **`import dvc_dat` no longer reads the filesystem.** `do.configure(source)`
  is explicit, and mounts onto the same `do` object, so a name imported before
  it keeps working. The `dat` CLI configures itself.
- `do.expand_spec` is renamed `do.resolve_base` (it resolves `dat.base`; the
  name now belongs to the `{}` expander). `do.merge_configs` is gone — the one
  merge is `merge_dicts`, in which an override of `0`, `""` or `false`
  overrides.
- `dat.base` accepts a **list**, merged left to right with later entries
  winning. `dat.base` is removed from a stored spec rather than set to `null`.

### The `{}` grammar

- `expand(text, vars=None)` and `expand_spec(spec, vars=None)` are public and
  exported. An undotted `{name}` is a built-in (`YYYY YY MM DD HH mm SS now cwd
  unique`) or a key of `vars`; a dotted `{a.b}` resolves through `do.load` at
  run time; `{{` is a literal brace; a string that is exactly one reference
  yields the referenced object.
- References are expanded once, at create (see above); `Dat.get_spec()` is
  the file.
- A spec value beginning with `{` must be quoted in YAML or it arrives as a
  dict; `validate_spec` names that case.

### The `dat` command line

- One grammar: `dat TARGET [ARG ...] [KEY=VALUE ...]`, plus the reserved
  words `dat list [PREFIX]`, `dat info`, `dat version` and `dat --help`.
  There is no `do` verb.
- **Keyword arguments are `KEY=VALUE`**, not `--keyword value`. The 1.x
  `--keyword value` / `--flag` forms are gone; the only flags left are
  `--set DOTTED.KEY=VALUE` (repeatable; `--sets` is gone), `--json`,
  `--dry-run`, `--usage`, `--help`, `--version` and `--info`.
- Every fixed argument and every `KEY=VALUE` value is read as a **YAML
  scalar**: `7` is an int, `true` a bool, `[1,2]` a list, `"x"` a string, and
  a bare word stays a string. `--` ends the options.
- **Exit codes**: `0` ran, `1` the run raised or the command line was
  malformed, `2` the target does not load. A failure prints one line on
  stderr and no traceback; `DAT_DEBUG=1` gives the traceback. `do_argv`
  returns the exit code, and `dat --version` / `dat --help` work with no
  config in reach.
- `dat list`, `dat info` and `dat version` are reserved words, so they no
  longer resolve through the namespace; a target with one of those names is
  not reachable from the shell.
- New reference page: `docs/cli.md`.

### `bin/dat` — the bootstrap

- A POSIX `sh` script, checked in and copied wherever it is useful, that is
  the `dat` command from any directory with no environment activated: it
  walks up to the nearest `.dataconfig.yaml` (exit `3` with a message if there
  is none), picks a command — `$DAT_RUN`, the config's `run:` key,
  `.venv/bin/python -m dvc_dat` beside the config, then `python3 -m dvc_dat`
  — and `exec`s it with the arguments appended and the working directory
  unchanged. With an environment active the console script of the same name
  shadows the copy and does the same thing.
- `.dataconfig.yaml` takes a **`run:`** key for that command (`uv run dat`,
  `conda run -n ml dat`); a relative path in its first word resolves against
  the config's folder. `DataConfig.run` carries it. The library never reads
  it — only the bootstrap does.

### Spec fields

- `dat.path` is renamed **`dat.name`**, and it stays in the stored spec (1.x
  popped it).
- The `dat` section is `kind`, `base`, `name`, `do`, `args`, `kwargs`,
  `target_exists`.

### Validation without pydantic

- `pydantic` is no longer a dependency. `DataConfig` is a dataclass and
  `DatSpec` / `DatSpecCore` / `Dat._SPEC_TYPE` are gone, so `dat.spec.dat.kind`
  no longer works — use `dat.get_spec()["dat"]["kind"]`.
- `Dat.validate_spec(cls, spec) -> spec` is a classmethod hook called by
  `create` and `load` on the class `dat.kind` names. A subclass overrides it;
  a schema library inside it is the consumer's choice and dependency.
- An unknown key in a `.dataconfig.yaml` now raises, naming the file, the key
  and the known keys. `remote_prefix`, `default_remote` and `dat:` are no
  longer config keys.

### Removed

`Dat.run` and its `_result_.yaml` keys (`start_time`, `success`,
`execution_time`, `end_time`, `run_metadata`) · `Dat.is_valid` · the `Dat.path`
property · `pull_if_missing` · `create_from_template` · the module-level
`load`/`_dynamic_load_dat_class` in `dat.py` · `DatMethod` · `MethodManager` ·
`dynamic_load_fn` · `load_dict` · `DAT_VERSION` · the `files_shallowly` mount.

### Renamed modules

`dvc_dat/dat.py` → `dvc_dat/core.py` (so `dvc_dat.dat` stops meaning a
submodule) and `dvc_dat/do_fn.py` → `dvc_dat/do.py`.

### Migrating from 1.x

| 1.x | 2.0 |
|-----|-----|
| `from dvc_dat.dat import Dat` | `from dvc_dat import Dat` |
| `Dat.manager.do` | `do` |
| `DoManager()` | `Do()` |
| `do.expand_spec(spec)` | `do.resolve_base(spec)` |
| `do.merge_configs(a, b)` | `merge_dicts(a, b)` |
| `dat.spec.dat.kind` | `dat.get_spec()["dat"]["kind"]` |
| `dat.path` (property) | `dat.get_path()` |
| spec key `dat.path` | spec key `dat.name` |
| `Dat.run()` | `do(dat)` |
| `do(dat, *args)` re-runs in place | `do(dat)` re-runs; with args it forks |
| `dat cmd ARG --keyword value` | `dat cmd ARG keyword=value` |
| args appended to `dat.args` | args **replace** `dat.args` |
| args/kwargs read from `_result_.yaml` | read from the forked `_spec_.yaml` |
| pydantic spec models | `Dat.validate_spec` override |
| config `remote_prefix` / `default_remote` / `dat:` | delete them |
| config `local_prefix` + `extra_local_prefixes` | `dat_folders: [first, ...]` |
| config `python:` | `run: .venv/bin/python -m dvc_dat` (or `uv run dat`) |
| `dat do TARGET` | `dat TARGET` |
| `--set KEY VALUE` · `--sets a=1,b=2` | `--set KEY=VALUE`, repeated |
| `get_spec(raw=True)` | `get_spec()` — the file holds the expanded values |
| `Dat.manager.sync_folder` | `Dat.manager.dat_folder` |
| implicit config on import | first use reads it; `do.configure()` for a chosen one |
| config `mount_commands:` | `do.mount(...)` calls in your program; `run: python -m mypkg.main` for the shell |
| `do.mount_all(cmds, relative_to)` | the `do.mount(...)` calls themselves |
| `bin/X TARGET` | `bin/dat TARGET` — the same word as the console script |

Consumers pin the tag: `dvc_dat @ git+https://github.com/oblinger/dvc-dat@v2.0.0`.

## 1.2.0 — 2026-09-21

- Import on Python < 3.11 fixed: `Self` now comes from `typing_extensions` (was `typing`, so the package failed to import on 3.10 despite `requires-python >= 3.8`).

- Docs describe the code: `.dataconfig.yaml` key is `local_prefix` (the
  documented `sync_folder` was silently ignored); `file:` mounts need `at:`;
  `{cwd}` is the full path, `{unique}` is empty then `_2`, `_3`; `{now}`
  documented; `Dat.manager.exists`; `Dat.create` does not expand `dat.base`;
  the unimplemented `files_shallowly` mount and `--get` / `--USAGE` flags are
  no longer advertised.
- `dat --info` works again (it read a `DatManager.folder` that does not exist).
- `xlsxwriter` is an optional dependency: `pip install dvc_dat[excel]`.
- Semver rule in `docs/about.md`.
- CI: GitHub Actions runs `uv run python -m pytest` on push to `main` and on
  every pull request.
- Package is correct on a machine that is not the author's: the committed
  self-referencing `dvc_dat/dvc_dat` symlink is gone, `do_fn` is imported
  unconditionally (the `except ImportError` guard could only hide a real bug),
  and suite-generated dats under `tests/test_sync_folder/anonymous/` are
  gitignored.
- 451 committed test-suite artifacts removed.

## 1.1.0 — 2025-11-28

Consolidation of the `sv-update` line on top of the runnable-dat work.

- `dat.py` is standalone again: `config.py` and `utils.py` folded in.
- `DataConfig` with `mount_commands`; do-system init moved to `do_fn.py`.
- `Dat.create()` accepts a string or YAML spec; `resolve_dat_folder` interface.
- `target_exists` parameter skips re-execution when the target is present.
- `Dat.run()` routes through the do-system instead of `dynamic_load_fn`.
- Docs: `concepts.md`, `spec-format.md`, `mount-commands.md`.
- Examples consolidated onto test data; notebooks fixed; 73 tests green.
- Removed: `dat_io.py` stub, `_old_init_logic.py`.

## 1.0.x (2025-01 … 2025-11)

Runnable dats.

- `Dat` is the base structure carrying its config; spec is public;
  `create`/`load` exposed on `Dat`; manager made private.
- Pydantic models validate the spec.
- Running a dat writes a results file with run metadata; results metadata
  loads back; a dat is not executed twice.
- `pull_if_missing` on load; settings unified into YAML with the dat spec.
- `just` interface; template creation decoupled from loading.

## 1.00.05 — 2024-06-20

First versioned release: `Dat` folders with `_spec_.yaml`, the do-system with
mount commands, dat caching, multiple dat folders, run duration and start
time recorded.
