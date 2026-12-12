---
description: "dvc-dat in ten minutes: the problem, two design goals, a worked example, and the evidence."
---
:>> [DAT](DAT.md) → [tour](tour.md) 
# A tour of DVC-DAT
<div class="tour-goto" markdown>

| Go straight to       |                                                                                     |
| -------------------- | ----------------------------------------------------------------------------------- |
| **The Code**         | [github.com/oblinger/dvc-dat](https://github.com/oblinger/dvc-dat)                  |
| **The Architecture** | [The dat, the ledger, and where they meet](DAT%20Architecture.md)                   |
| **See it run**       | [Rerunning](DAT%20Demos/demo-rerunning.ipynb), the notebook this tour walks through |
| **Whole API**        | [API walkthrough](DAT%20Demos/api-walkthrough.ipynb), as one notebook               |
| **Install it**       | [Install, run and test](install.md)                                                 |

</div>

## **The problem**
<p class="tour-problem">Python execution &amp; data, persisted with fine-grained provenance, to speed and improve ML experimentation.</p>

## **The solution**

**Dat** encapsulates any Python object, such as a trained model or a dataset, plus any attached folder tree of its logs and other data. It is persisted transparently and available wherever the project's byte store lives, on any cloud the project plugs in.

**Ledger** is an append-only database of Python objects, on Datomic's model, that also records detailed provenance: the code, inputs and data state behind every result. That allows careful comparisons across related Python executions.

## Design goals

### 1. A minimalist, Python-native layer over best-in-class open-source tools

- **Git** integration is used to pin computation to the exact code it ran.
- **Cloud buckets** provide artifact persistence, transparently across clouds.
- **Postgres/SQL** holds append-only functional data in graph-based triples format.
- **Fits inside data and orchestration tools** such as DVC, MLflow, Airflow and Slurm: a dat is an ordinary file-folder and a `@dat.fn` an ordinary Python function, so those tools version, log and schedule them as they would anything else. One decorator; no server, no pipeline language.

### 2. Agentic code optimization

An agent edits a few lines of code, then needs the differential outcome, propagated efficiently through Python re-execution across a large dataset. Two pieces deliver that:

- **Functionally defined persistent artifacts** ([using the Dat class](api/core.md)). Each result is stored with the function, code and inputs that made it, so a changed line invalidates exactly what depended on it.
- **An append-only, Datomic-like database** ([using the ledger](api/ledger.md)). Every revision is a complete snapshot, so an old result and a new one are rerun and compared against the same state.

Together they make re-execution local: only what a change touches runs again, up to a thousand times faster than rerunning from scratch.

## One worked example

This example shows a three-stage ETL pipeline computing over a year's worth of weather for three cities:

```python
@dat.fn                           # runs with provenance in the ledger
def daily_comfort(rev, *, city):  # score each day
    weather = rev.load(f"weather/{city}")
    ...

@dat.fn
def city_comfort(rev, *, city, start, end):  # count a city's comfortable days
    days = rev.run("mnt.comfort.stages.daily_comfort", city=city)
    ...
```

A third, `comfort_report` in `report.py`, picks the most comfortable cities. Asked for the report, everything runs once:

```python
report = L.at().reduce(REPORT, over=cities,
                       start="2026-06-01", end="2026-09-01")
# → {'comfortable': '213/1095 days', 'top': ['Austin', 'Boston']}
# ran: {'daily_comfort': 3, 'city_comfort': 3, 'comfort_report': 1}
```

Edit one line of `report.py` (the top two cities become the top one), commit, ask again. Only the report reruns:

```python
# ran: {'daily_comfort': 0, 'city_comfort': 0, 'comfort_report': 1}
```

Add a fourth city. Only its stages run, and the report extends the old one rather than rebuilding it:

```python
# ran: {'daily_comfort': 1, 'city_comfort': 1, 'comfort_report': 1}
```

A stage that declares `path` gets a folder. Whatever it writes there, logs included, is stored and tracked with its result and comes back as a folder:

```python
@dat.fn
def train(rev, *, game: str, path: Path) -> Dat:
    (path / "train.log").write_text(...)
    return Dat(path)

rev.run("mnt.demo_game.etl.logged.train", game="G1").path / "train.log"
```

The full runs: [ETL pipelines](DAT%20Demos/demo-etl.ipynb), and the log coming back in [Ledger: dats](DAT%20Demos/ledger-dats.ipynb).

## One call, end to end

1. A `@dat.fn` function is called with its keys.
2. The ledger looks the call up. If every module and input it recorded still holds at the revision asked, the stored result comes back and nothing runs.
3. Otherwise a fresh worker process runs it in a sandbox where only the mounted code is loaded and every read is recorded.
4. A function that builds a dat is handed a fresh folder; it writes its files there and returns `Dat(path)`.
5. The files go to a store addressed by hash, and the ledger stores the dat as a value whose bytes are its manifest, `{relpath: sha256}`.
6. Later, `pin` keeps the commit alive and `rerun` rebuilds the result and compares.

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
