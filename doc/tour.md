---
description: "dvc-dat in ten minutes: six design decisions and what each was chosen over, a run to repeat, and the evidence."
---
:>> [DAT](DAT.md) → [tour](tour.md) 
# A tour of DVC-DAT
**The problem:** Python execution and data that are persistent, with fine-grained provenance.

**The dat** is a Python object, such as a trained model or a dataset, attached to a folder tree of its logs and other data. It is persisted transparently and available wherever the project's byte store lives, on any cloud the project plugs in.

**The ledger** is an append-only database of Python objects, on Datomic's model, that also records detailed provenance: the code, inputs and data state behind every result. That allows careful comparisons across related Python executions.

**Where it sits.** Not an alternative to DVC or MLflow: a layer for the Python side of the work. A dat is an ordinary folder, so DVC can version it and MLflow can log it.

| Go straight to | |
| --- | --- |
| **Code** | [github.com/oblinger/dvc-dat](https://github.com/oblinger/dvc-dat) |
| **Architecture** | [The dat, the ledger, and where they meet](DAT%20Architecture.md) |
| **See it run** | [Rerunning](DAT%20Demos/demo-rerunning.ipynb), the notebook this tour walks through |
| **Whole API** | [API walkthrough](DAT%20Demos/api-walkthrough.ipynb), one notebook |
| **Install** | [Install, run and test](install.md) |

**What it is not.** Not a dashboard, a job scheduler, a workflow engine or a hosted service. Functions stay ordinary Python in a git repository, marked with one decorator, `@dat.fn`. No server, no pipeline language.

## How it fits together

**Two entry points.** `Dat.manager.run` is the dat layer on its own: it forks a spec into a new folder and runs it. `@dat.fn` is the ledger's: a function whose every call is recorded and remembered. They meet when a `@dat.fn` function builds a dat.

**One call, end to end:**

1. A `@dat.fn` function is called with its keys.
2. The ledger looks the call up. If every module and input it recorded still holds at the revision asked, the stored result comes back and nothing runs.
3. Otherwise a fresh worker process runs it, loading only mounted code and recording every read.
4. A function that builds a dat is handed a fresh folder; it writes its files there and returns `Dat(path)`.
5. The files go to a store addressed by hash, and the ledger stores the dat as a value whose bytes are its manifest, `{relpath: sha256}`.
6. Later, `pin` keeps the commit alive and `rerun` rebuilds the result and compares.

## Six design decisions

### 1. Fuse open-source tools into one Python-native framework

- **Problem.** Persistence and provenance each need storage, versioning and a database, and wiring those by hand for every project is where provenance gets lost.
- **Choice.** Fuse existing open-source tools behind one Python API:
  - **Git commits** pin the exact code a computation ran.
  - **Cloud buckets and local file trees** back the artifacts, for transparent persistence.
  - **An append-only, SQL-based triple store** (SQLite, or Postgres for a team) keeps data and configuration with their provenance.
- **Rejected: a new service with its own storage and pipeline language.** More control, but every team would have to adopt and run it; building on tools teams already use keeps the cost of entry to one decorator.
- **Code.** Storage backends by URI scheme: [`ledger/backends.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/backends.py). The triple store: [`ledger/store.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/store.py). Commits: [`ledger/pin.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/pin.py).

### 2. Facts are appended, never overwritten

- **Problem.** Edit the data a result was computed from, and the result can no longer be explained.
- **Choice.** Every fact is a row stamped with its revision; ending a fact is another row. `L.at(3)` is the ledger as it stood at revision 3; `L.at("2026-02-01")`, as it stood on that date.
- **Rejected: mutable records**, a table of runs updated in place. Simpler to query, but each update erases the state an earlier result read. Appending costs storage and a pass over a fact's rows at read time; in exchange, two readers at one revision always see the same thing.
- **Code.** The quads table and its indexes: [`ledger/store.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/store.py). Reads at a revision: [`ledger/rev.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/rev.py). Writes: [`ledger/txn.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/txn.py).

### 3. A dat is its own recipe; arguments fork a spec

- **Problem.** An output folder rarely says how it was made; the arguments live in a shell history or a tracking table.
- **Choice.** `Dat.manager.run(template, epochs=200)` does not pass `epochs` to a function. It writes a new spec carrying `epochs: 200`, creates that dat, and runs it with no call-site arguments. The spec is the record. Running a recipe again makes a new dat; no run rewrites one.
- **Rejected: arguments passed beside the folder**, with metadata in a database. Then the folder needs the database to say what it is. A self-describing folder can be copied, inspected and re-run with ordinary tools.
- **Code.** `DatManager.run` in [`core.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/core.py); the rule in [Concepts](concepts.md#arguments-fork-a-spec-they-never-ride-beside-it).

### 4. Provenance down to the bytes of each module loaded

- **Problem.** A commit id does not say what code ran. The working tree may be dirty, and the caller may have imported other code first.
- **Choice.** A mounted function runs in a fresh process forked for the one call. An import hook loads only mounted code from the repository. An audit hook keeps the record complete: a read outside the mounts and stored data, a write outside the output folder, network other than the ledger's database, or a new process would be a dependency the ledger cannot see, so it is refused. Each module loaded is recorded by sha256; that set is the code's identity, the commit only a description beside it. This is provenance tracking, not a security boundary: it exists so every result knows exactly what it depended on, and reproducibility follows from that.
- **Rejected: recording the commit, in the caller's process.** The commit misses uncommitted edits; an in-process call can read whatever the caller left in memory. The cost: a fork per call, and a body that must start a subprocess runs unsandboxed.
- **Code.** The worker and its guards: [`ledger/sandbox.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/sandbox.py). The code identity: [`ledger/code.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/code.py).

### 5. A call seen before is answered from the ledger

- **Problem.** Re-running a whole experiment to change one stage is slow, and a cache keyed on arguments goes stale when code or data change.
- **Choice.** A result is stored with its function, keys, code identity and every value it read. A later call with the same function and keys hits only if each recorded item still holds at the revision asked: the modules re-hashed now, each input as it is at that revision. A change recomputes only what depended on it.
- **Rejected: a cache keyed on arguments, or on file timestamps as `make` does.** Both are cheap. Neither sees an edited module or a corrected input row, so both can return a wrong answer silently.
- **Code.** The lookup and the run: [`ledger/fn.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/fn.py). Each recorded item and when it holds: [`ledger/trace.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/trace.py).

### 6. Rerun at the result's own commit, and report what happened

- **Problem.** A stored result does not show it can be made again. Its commit may be gone: a squash-merge with the branch deleted leaves it unreachable, and garbage collection removes it.
- **Choice.** `pin(value)` tags the value's commit `dat/<commit12>` and pushes the tag before returning. `rerun(value)` checks that tag out, runs the function in a fresh interpreter over the revision the value read, and compares hashes. The outcome is `reproduced`, or a difference judged by the function's claim: under `@dat.fn(reproducible="exact")`, `differed-deterministic`, which `pin(value, rerun=True)` raises; with no claim, `differed-nondeterministic`, reported only.
- **Rejected: rerunning at the current checkout.** That asks whether today's code agrees, and lets present code hide a change. The rerun uses only what the value names: its commit and its revision.
- **Code.** [`ledger/pin.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/pin.py); the claim in [`ledger/claim.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/claim.py).

## A walkthrough: rerun and reproduced

The [Rerunning](DAT%20Demos/demo-rerunning.ipynb) notebook runs this end to end:

1. A git repository holds one `@dat.fn` function, `frame_rate`, reading two rows about a clip; it is mounted into a fresh ledger.
2. The clip's rows are written four times over a year, each a revision.
3. A sweep over nine monthly revisions finds four distinct states of the rows, so the function runs four times. A second sweep runs nothing.
4. The code is changed and committed. Every revision now misses: runs go from 4 to 8, and the old results stay, answering for the old code.
5. The first result, made by the first commit from the February rows, is pinned and rerun with the checkout at the second commit. The rerun checks the first commit out, reads February's revision, and reports `reproduced`.

To run it yourself (the first `uv run` builds the environment; the script then takes under 20 seconds, in a temporary folder):

```bash
git clone https://github.com/oblinger/dvc-dat && cd dvc-dat
uv run python "doc/DAT Demos/demo-rerunning.py"
```

Among its last lines (the commit id changes on every run, the hash does not):

```text
runs now: 8
pinned as: dat/ccdd678dcb16
outcome: reproduced
hash, then and now: 6dc028e76842 6dc028e76842
```

Next: the [API walkthrough](DAT%20Demos/api-walkthrough.ipynb), the whole surface on one page, and [Ledger: triples](DAT%20Demos/ledger-triples.ipynb), the data model from the rows up. The other seven are on [Tutorials](tutorials.md).

## Where to read the code

The `dvc_dat.ledger` package, bottom up. Each file opens with a docstring stating its contract.

- [`store.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/store.py): the `Store` interface, the SQLite backend, the quads table, the bytes-by-hash store.
- [`backends.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/backends.py): backends chosen by URI scheme; a folder and Postgres serve one `Store`.
- [`rev.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/rev.py): `Rev`, a frozen view at one revision, where every read lives.
- [`trace.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/trace.py): what a call depended on, and when each item still holds.
- [`code.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/code.py): code identity from the bytes loaded; why the version string is not part of it.
- [`pin.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/pin.py): `pin` and `rerun`, every refusal and outcome.

The [API reference](api/index.md) is generated from these docstrings.

## How it is verified

- **Tests.** 2,193 pytest tests. In [CI on 2026-12-09](https://github.com/oblinger/dvc-dat/actions/runs/48423339546), with Postgres: 2,171 pass, 16 skip, 6 are expected failures. Without Postgres its cases skip and 1,598 pass.
- **CI** ([test.yml](https://github.com/oblinger/dvc-dat/blob/main/.github/workflows/test.yml)) runs on every push to `main` and every pull request touching code: Python 3.11 and 3.14; three install tiers (base, `expand`, every extra); once in a single process, to catch state leaking between tests; once against Postgres 16.
- **Coverage.** 86% of 11,353 statements, from the on-demand [coverage workflow](https://github.com/oblinger/dvc-dat/blob/main/.github/workflows/coverage.yml) with Postgres. Lines a sandboxed body runs in its worker are not counted, so `sandbox.py` reads 52%.
- **Notebooks.** The suite executes nine of the ten tutorial notebooks top to bottom, and checks all ten against the scripts they are generated from.
- **Versions.** Semver, every change in the [changelog](https://github.com/oblinger/dvc-dat/blob/main/CHANGELOG.md). The current release is 3.2.0, the third major; [About](about.md) says what each major means.

## Limits and what comes next

- **Rerun judges bytes only.** A close-enough difference is reported `differed-as-allowed`; judging "good enough" needs a comparator that does not exist yet.
- **The sandbox has gaps.** A body that needs a subprocess runs unsandboxed. A body holding a Postgres driver can write through a connection of its own.
- **The platform is a short tag**, `<os>-<machine>-py<X.Y>`; naming GPU, CUDA and library versions is designed, not built.
- **Not built yet:** a per-region mirror of stored bytes, and a PyPI package; install is from GitHub.
