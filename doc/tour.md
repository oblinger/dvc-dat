---
description: "A ten-minute tour of dvc-dat: the problem, the two concepts, the design decisions and what each was chosen over, and how it is verified."
---
# A tour of DVC-DAT
The problem, the two concepts, five design decisions, a walkthrough, where to read the code, how it is tested, and what is not done yet.

## The problem

An experiment, an evaluation or a data pipeline produces a number, and weeks later someone asks where it came from.
The honest answer needs the exact code, the exact inputs and the state of the data at that moment, and most projects keep none of the three in a form that can be checked.

dvc-dat records all three for every result, and can rebuild a result from them and say whether the bytes came out the same.

**What it is not.** It is not a dashboard, a job scheduler, a workflow engine or a hosted service.
Your functions stay ordinary Python in an ordinary git repository, marked with one decorator, `@dat.fn`.
The ledger is a folder on your disk, or a Postgres database when a team shares one. There is no server to run and no pipeline language to learn.

## Two concepts

[![The dat, the ledger, and where they meet](DAT%20Architecture.svg)](DAT%20Architecture.md)

**The ledger** is an append-only database of facts. Each fact is a row (subject, predicate, object) written at a revision. A write adds rows under a new revision; nothing is updated or deleted. Every read is made against one revision, and a revision never changes.

**The dat** is a Python object backed by a folder. The folder holds `_spec_.yaml`, the complete recipe that made it, the files the run wrote, and `_result_.yaml`, what the run returned. The spec needs no arguments from outside: it is a recipe for itself.

**Where they meet.** A dat is stored in the ledger as a value. Its bytes are the folder's manifest, `{relpath: sha256}`, and the files go to a content-addressed store. The ledger stores, finds and depends on a folder the way it does any other value.

The [Architecture](DAT%20Architecture.md) page names every box in the figure.

## Five design decisions

### 1. Facts are appended, never overwritten

- **Problem.** A result is computed against some state of the data. If that state is later edited in place, the result can no longer be explained.
- **Choice.** Every fact is a row stamped with the revision it was written at. Ending a fact is itself a row, recorded with when and why. `L.at(3)` is the whole ledger as it stood at revision 3; `L.at("2026-02-01")` is the latest revision at that date.
- **Rejected: mutable records** (a table of runs and settings, updated in place). Simpler to query, but each update erases the state an earlier result was computed from. The append-only table costs storage and a fold at read time; in exchange, two readers at one revision always see the same thing.
- **Code.** The quad table and its two indexes in [`ledger/store.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/store.py); reads folded at a revision in [`ledger/rev.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/rev.py); writes in [`ledger/txn.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/txn.py).

### 2. A dat is its own recipe; arguments fork a spec

- **Problem.** An output folder usually says nothing about how it was made. The arguments live in a shell history, a launcher script or a separate tracking table.
- **Choice.** `run(template, epochs=200)` does not pass `epochs` to a function. It writes a new spec with `epochs: 200` in it, creates the dat that spec describes, and runs that dat with no call-site arguments. The spec is the record. No run rewrites a dat; running a recipe again makes a new dat beside it.
- **Rejected: arguments passed beside the folder at run time**, with metadata kept in a database. Then the folder depends on that database being up to say what it is. A self-describing folder can be copied, inspected and re-run with ordinary tools.
- **Code.** `Dat` and `DatManager.run` in [`core.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/core.py); the rule is written out in [Concepts](concepts.md).

### 3. Provenance down to the bytes of each module loaded

- **Problem.** A commit id does not say what code ran. The working tree may be dirty, and the caller's process may have imported other code first.
- **Choice.** A function under a mounted repository runs in a fresh process forked for that one call. An import hook loads mounted code from the mounted tree and refuses a module of the repository that no mount covers. An audit hook refuses reads outside the mounts and the stored data, writes outside the output folder, network access other than the ledger's own database, and new processes. Every mounted module the call loads is recorded by its sha256, and that set of hashes is the code's identity. The commit is kept beside it as a description.
- **Rejected: recording the commit alone, and running in the caller's process.** The commit misses uncommitted edits, and an in-process call can read whatever the caller imported or left in memory. The sandbox costs a fork per call, and a body that must start a subprocess has to run unsandboxed.
- **Code.** [`ledger/sandbox.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/sandbox.py) (the worker and its guards); [`ledger/code.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/code.py) (the code identity).

### 4. A call seen before is answered from the ledger

- **Problem.** Re-running a whole experiment to change one stage is slow, and caching by arguments alone returns stale results when the code or the data changed.
- **Choice.** A call's result is stored with its function, its keys, its code identity and every value it read. A later call with the same function and keys is a hit only if those recorded dependencies still hold at the revision asked: the modules re-hashed as they are now, each input as it is at that revision. A change recomputes only what depended on it.
- **Rejected: a cache keyed on arguments, or on file timestamps as `make` does.** Both are cheap to check. Neither sees an edited module or a corrected input row, so both can return a wrong answer silently.
- **Code.** The lookup and the run in [`ledger/fn.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/fn.py); the recorded reads in [`ledger/trace.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/trace.py).

### 5. Rerun at the result's own commit, and report what happened

- **Problem.** A stored result proves nothing about whether it can be made again. The commit that made it may be gone: a squash-merge with its branch deleted leaves it unreachable, and garbage collection removes it.
- **Choice.** `pin(value)` tags the value's commit `dat/<commit12>` and pushes the tag before it returns. `rerun(value)` checks that tag out, runs the function in a fresh interpreter over the revision the value read, and compares the hash. The outcome is `reproduced`, or a named kind of difference judged by the function's own claim: a function marked `@dat.fn(reproducible="exact")` that differs gives `differed-deterministic`, which `pin(value, rerun=True)` raises as an error; one with no claim gives `differed-nondeterministic`, reported and not raised.
- **Rejected: rerunning at the current checkout.** That answers a different question, whether today's code agrees, and present code would hide a change. The rerun uses only what the value named: its commit and its revision.
- **Code.** [`ledger/pin.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/pin.py).

## A walkthrough: rerun and reproduced

The [Rerunning](DAT%20Demos/demo-rerunning.ipynb) notebook runs this end to end, with its outputs kept. In outline:

1. A small git repository holds one `@dat.fn` function, `frame_rate`, that reads two rows about a clip. The repository is mounted into a fresh ledger.
2. The clip's rows are corrected four times over a year. Each correction is a revision, and `L.at("2026-02-01")` reads the rows as they stood that day.
3. The function runs over a sweep of nine monthly revisions. They name four distinct states of the rows, so the function runs four times. A second sweep runs nothing.
4. The function's code is changed and committed. Every revision now misses, so the four states run again (runs go from 4 to 8); the old results stay, answering for the old code.
5. The first result, computed by the first commit from the February rows, is pinned and rerun. The checkout is now at the second commit and the rows have moved twice since. The rerun checks the first commit out, reads the February revision, and prints `outcome: reproduced` with the two hashes equal.

## Where to read the code

- [`ledger/rev.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/rev.py): every read lives on `Rev`, a frozen view at one revision. Start with its module docstring.
- [`ledger/pin.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/pin.py): `pin` and `rerun`. Its docstring lists each refusal and each outcome.
- [`ledger/code.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/code.py): how code gets an identity from the bytes it loaded, and why the version string is not part of it.
- [`ledger/backends.py`](https://github.com/oblinger/dvc-dat/blob/main/dvc_dat/ledger/backends.py): the two backend registries by URI scheme. A folder (SQLite) and Postgres serve one `Store` interface.

Each module opens with a docstring stating its contract. The [API reference](api/index.md) is generated from them.

## How it is verified

- **Tests.** About 2,190 pytest tests. At commit `901865c`, with a Postgres server available, 2,171 pass, 16 are skipped and 6 are expected failures. Without Postgres its cases skip and 1,598 pass.
- **Continuous integration** runs on every push to `main` and on every pull request that touches code: the suite on Python 3.11 and 3.14, on three install tiers (base, `expand`, every extra), once in a single process to catch state leaking between tests, and once against Postgres 16. A separate check fails any change that refers to a private workspace.
- **Coverage.** 86% of 11,353 statements, from the on-demand coverage workflow with Postgres. Code a sandboxed body runs in its worker process is not measured, so `sandbox.py` reads lower than it is exercised.
- **Notebooks.** The ten tutorial notebooks are executed top to bottom by the test suite, and each must match the script it is generated from. The site shows them with their outputs.
- **Versions.** Releases follow semver, with every change listed in the [changelog](https://github.com/oblinger/dvc-dat/blob/main/CHANGELOG.md). The current release is 3.2.0, the third major version; see [About](about.md) for what each major means.

## Limits and what comes next

- **Rerun judges bytes only.** A result that differs but is close enough is reported as `differed-as-allowed`; deciding "good enough" needs a comparator that does not exist yet.
- **The sandbox has known gaps.** A body that needs a subprocess must run unsandboxed, outside the guards. A body holding a Postgres driver can still write through a connection of its own.
- **The platform is a short tag** (`<os>-<machine>-py<X.Y>`); naming the GPU, CUDA and library versions is designed, not built.
- **A mirror** of stored bytes per cloud region, with a table of where each blob is, is designed, not built.
- **Install is from GitHub**; the package is not on PyPI yet.
