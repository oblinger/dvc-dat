# Landing page: base materials
Raw material for the README and the docs site's front page. Nothing here is laid out; whoever designs the public pages picks what is used and where. This file lives on the `landing-materials` branch only and is not meant for `main`.

Every statement below is taken from the current README, `doc/index.md`, `doc/concepts.md` or `doc/DAT Architecture.md`, except the quickstart, which was run as written against this branch on 2026-11-30.

## 1. One sentence: what it is

Three candidates.

- **A.** dvc-dat is a ledger for Python work: every result is stored with the exact code and inputs that made it, so any result can be rebuilt and any past state can be read back.
- **B.** A functional database for experiments: facts are added and never overwritten, calls are remembered with the commit that ran them, and outputs are folders that carry their own recipe.
- **C.** (today's tagline) Datomic for Python: a functional DB for ML experiment tracking.

Note on C: it only lands for a reader who knows Datomic. A or B says the same to everyone.

## 2. What sets it apart

One line each, with where the reader goes next. Five is the most a 60-second page holds; the first three carry the story.

| Point | One line | Leads to |
| --- | --- | --- |
| A result knows<br>how it was made | A call through the ledger is sealed with its inputs and the git commit that ran it; `rerun` rebuilds it from those and reports whether it reproduced. | [Rerunning](https://oblinger.github.io/dvc-dat/DAT%20Demos/demo-rerunning/) |
| Nothing is<br>overwritten | Every fact is true from one revision on; `L.at(3)` is the whole ledger as it stood at revision 3. | [The ledger: triples](https://oblinger.github.io/dvc-dat/DAT%20Demos/ledger-triples/) |
| A dat carries<br>its own recipe | A dat is a folder holding its files, its result, and a spec that is the complete recipe for it: no arguments ride beside it. | [Concepts](https://oblinger.github.io/dvc-dat/concepts/) |
| No call runs twice | A call already on the ledger is answered from the ledger; nothing executes. | [API walkthrough](https://oblinger.github.io/dvc-dat/DAT%20Demos/api-walkthrough/) |
| One namespace | Code, values and dats are reached by dotted names; a folder of a git repository joins by a mount and its functions run sandboxed. | [Mounts](https://oblinger.github.io/dvc-dat/mount-commands/) |

Also true, lower on the page if at all: a content-addressed store for objects and folder trees; the same ledger on SQLite (a folder) or Postgres.

## 3. Figure candidates

All four are already in the repo as SVG.

| File | Shows | Fit for a landing page |
| --- | --- | --- |
| `DAT Architecture` | the dat and the ledger and how they meet (`doc/DAT Architecture.svg`) | the best single picture of the whole |
| `DAT Ledger` | the ledger's parts (`doc/api/DAT Ledger.svg`) | a second figure, more detail |
| `Ledger Execution` | what happens in a call through the ledger (`doc/api/DAT Ledger Execution.svg`) | suits "a result knows how it was made" |
| `DAT Dat` | the parts of a dat (`doc/api/DAT Dat.svg`) | suits "a dat carries its own recipe" |

## 4. Quickstart

### 4a. Runs from a clean install, no setup (verified)

Printed `done` then `queued` when run in an empty folder.

```python
from dvc_dat.ledger import Ledger

# a folder, with SQLite inside
L = Ledger("quickstart-ledger", create=True)

# one transaction is one revision
with L.transaction(by="human:me") as t:
    t["run/7", "status"] = "queued"
first = t.rev

# a new fact is added; the old one is never overwritten
with L.transaction(by="human:me") as t:
    t["run/7", "status"] = "done"

print(L.at().get("run/7", "status"))          # done
print(L.at(first.id).get("run/7", "status"))  # queued
```

It shows only the second point (nothing is overwritten). A ledger object is a string, a JSON dict or list, or a reference; a bare number is refused, which is why the example uses a status and not a learning rate.

### 4b. The sample on the README today (not runnable as pasted)

The README's sample shows the stronger story (mount, run, remembered call, pin, rerun, a dat folder), but it needs a git repository named `my-experiments` holding `exp/train.py` with a `fit` function. A reader who pastes it gets an error. Options: keep it as an illustration and say so in one line; or ship that tiny repository as a template so the sample runs; or lead with 4a and link to the Rerunning notebook for the rest.

## 5. Where to go next

| Reader wants | Link |
| --- | --- |
| The whole picture | [Architecture](https://oblinger.github.io/dvc-dat/DAT%20Architecture/) |
| The ideas, in order | [Concepts](https://oblinger.github.io/dvc-dat/concepts/) |
| To watch it work | [Tutorials](https://oblinger.github.io/dvc-dat/tutorials/) (ten notebooks, outputs kept) |
| One task at a time | [How-to](https://oblinger.github.io/dvc-dat/how-to/) |
| Every function | [API reference](https://oblinger.github.io/dvc-dat/api/) |
| The code | [`dvc_dat/`](https://github.com/oblinger/dvc-dat/tree/main/dvc_dat), the ledger in [`dvc_dat/ledger/`](https://github.com/oblinger/dvc-dat/tree/main/dvc_dat/ledger) |

## 6. What the current pages do and do not do

- The README and `doc/index.md` already share a tagline, three bullets, a notebook table and the sample of 4b. The site's front page is the README's top with the section table added.
- Neither says in plain words why a reader should care before the first code block; the three bullets are dense ("triples-based, append-only, incrementally updated JSON structures").
- The README's lower half (Usage, Testing with the Postgres rules, the Demos list) is reference for a contributor, not for a first visit; it could move to the site.
- `pip install dvc-dat` is written in the README, but the package is not on PyPI yet.
- `doc/index.md` opens with a breadcrumb line that links `DAT.md`, a page that is not in the repository.
