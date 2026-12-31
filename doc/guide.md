:>> [DAT](DAT.md) → [guide](guide.md) 
# Guide: a first result
From an empty folder to a result the ledger remembers: computed once, answered from the ledger after that, and computed again only when its data or its code changes.

Needs: Python 3.11 or later, `git` with your name and email set, and [`just`](https://just.systems). Everything happens in one folder, `lab/`. The hashes, commits and platform you see will differ from those printed here.

## 1. Install

```bash
mkdir lab && cd lab
git init -q
python3 -m venv .venv
. .venv/bin/activate
pip install -q "git+https://github.com/oblinger/dvc-dat"
printf '.venv/\ndata/\n__pycache__/\ndvc_dat.just\n' > .gitignore
```

The extras are on [Install, run and test](install.md); this page needs none.

## 2. Make the project's ledger
A ledger is the project's history: what was stored, when, and what it was made from.

```bash
python -c "from dvc_dat.ledger import Ledger; print(Ledger(create=True).at())"
cat .datconfig.yaml
```

```text
Head(0)
default: root
namespace: ledger
```

It wrote `.datconfig.yaml`, which marks the folder as a project, and the ledger itself under `data/`. Revision 0 is empty.

## 3. Put some data on it

```python
# add_readings.py
import json
import sys

from dvc_dat import L
from dvc_dat.ledger import Value

sensor, numbers = sys.argv[1:]
v = Value.Blob(json.loads(numbers))
with L.transaction(by="human:me") as t:
    v.seal(t, name=f"readings/{sensor}")
print("sealed", v, "at revision", L.at().id)
```

```bash
python add_readings.py S1 '[20.0, 22.0, 24.0]'
```

```text
sealed readings/S1 at revision 1
```

`L` is the project's ledger. `Value.Blob` wraps any Python object; sealing it stores its bytes under their hash and gives it a name.

## 4. Write a function
A ledger function takes the revision first and keywords after, and says what it returns. It reads its input through `rev`, which is how the ledger learns what the result depends on.

```python
# readings/__init__.py
"""readings: what one sensor measured, summarised."""
__version__ = "0.1.0"
```

```python
# readings/stats.py
"""readings.stats: summaries of one sensor's readings."""
from dvc_dat import dat


@dat.fn
def mean(rev, *, sensor: str) -> float:
    """The mean of one sensor's readings."""
    numbers = rev.load(f"readings/{sensor}").obj
    print("computing the mean of", numbers)
    return sum(numbers) / len(numbers)
```

Commit it. Each result records the commit of the code that made it, so code with uncommitted changes is refused.

```bash
git add . && git commit -qm "the mean of a sensor's readings"
```

## 5. Run it, twice
Link the recipes the package ships beside a `justfile` that imports them, once per project:

```bash
ln -s "$(python -c 'import dvc_dat, pathlib; print(
  pathlib.Path(dvc_dat.__file__).with_name("dvc_dat.just"))')" dvc_dat.just
echo "import 'dvc_dat.just'" > justfile
git add justfile && git commit -qm "just run"
```

`alias=` names the result:

```bash
just run readings.stats.mean sensor=S1 alias=mean/S1
just run readings.stats.mean sensor=S1 alias=mean/S1
```

```text
computing the mean of [20.0, 22.0, 24.0]
ran  mean/S1
hit  mean/S1
```

The second call ran nothing: the same function, code and data already have an answer.

## 6. Read the result and where it came from

```python
# show.py
from dvc_dat import L

v = L.at().load("mean/S1")
print(v.obj, "from", v.dependencies["fn"],
      "at commit", v.dependencies["code/lab"])
```

```bash
python show.py
```

```text
22.0 from readings.stats.mean at commit 9587fe74
```

## 7. Change the data

```bash
python add_readings.py S1 '[20.0, 22.0, 24.0, 30.0]'
just run readings.stats.mean sensor=S1 alias=mean/S1
just history mean/S1
```

```text
sealed readings/S1 at revision 4
computing the mean of [20.0, 22.0, 24.0, 30.0]
ran  mean/S1
rev  by         predicate  object
  3  name       db/alias   #4624e328
  6  name       db/alias   #eec2dfb3
```

The function read `readings/S1`, that name now holds other data, so it ran. Nothing was overwritten: the old answer is still there at its revision.

```bash
python -c "from dvc_dat import L; print(L.at().load('mean/S1').obj,
  L.at(3).load('mean/S1').obj)"
```

```text
24.0 22.0
```

## 8. Change the code
Round the mean: make the last line of `readings/stats.py` `return round(sum(numbers) / len(numbers), 1)`, and run before committing:

```bash
just run readings.stats.mean sensor=S1 alias=mean/S1
```

```text
run: readings.stats.mean: the checkout of lab has uncommitted changes; a result would carry false provenance
```

Commit, run again, and ask why it ran:

```bash
git commit -qam "round to a tenth"
just run readings.stats.mean sensor=S1 alias=mean/S1
just why mean/S1 | tail -1
```

```text
computing the mean of [20.0, 22.0, 24.0, 30.0]
ran  mean/S1
since #eec2dfb3, its last target: code b12901fd -> eaf83bc0, code/lab 9587fe74 -> 7039c519
```

You have a project whose results say what made them, and are recomputed only when that changes.

## Where next

- [Tutorials](tutorials.md): start with the API walkthrough, then [An ETL chain](DAT%20Demos/demo-etl.ipynb) for steps that call steps.
- [How to use a ledger](how-to-ledger.md): your own value classes, a shared store for the bytes, memo policies.
- [Core Concepts](concepts.md): dats, results that are folders.
- [Glossary](glossary.md): the words this page used.
- [Troubleshooting](troubleshooting.md): when a step printed something else.
