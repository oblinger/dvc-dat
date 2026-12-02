# DVC-DAT

[![test](https://github.com/oblinger/dvc-dat/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/oblinger/dvc-dat/actions/workflows/test.yml) 
[![docs](https://github.com/oblinger/dvc-dat/actions/workflows/docs.yml/badge.svg?branch=main)](https://oblinger.github.io/dvc-dat/) 

**Every result remembers how it was made.**

dvc-dat is a ledger for Python work. Run a function through it and the result is stored with the exact code and
inputs that produced it. Later you can ask where any number came from, rebuild it, or read the whole record as it
stood last month.

## What you get

- **Results you can rebuild.** `rerun` re-executes a result at its own commit, from its own inputs, and tells you
  whether it reproduced.
- **Nothing is overwritten.** Every fact is kept with the revision it became true at. `L.at(3)` is everything as it
  stood at revision 3.
- **No call runs twice.** A call the ledger has already seen, with the same code and inputs, is answered from the
  ledger.
- **Outputs that explain themselves.** A result can be a dat: a folder holding its files and the complete recipe
  that made it.

Your functions stay ordinary Python in an ordinary git repository, marked with one decorator, `@dat.fn`. The ledger
is a folder on your disk, or a Postgres database when a team shares one.

## In ten lines

An illustration: `my-experiments` stands for your own git repository, whose `exp/train.py` holds a function
`fit(rev, *, lr: float)` marked `@dat.fn`. The [Rerunning](https://oblinger.github.io/dvc-dat/DAT%20Demos/demo-rerunning/) 
notebook runs the same steps end to end.

```python
from dvc_dat.ledger import Ledger

L = Ledger("experiments", create=True)
with L.transaction(by="human:me") as t:
    t.ns.mount("mnt.exp", root="exp", repo="my-experiments")

model = L.at().run("mnt.exp.train.fit", lr=1e-3)  # runs, sealed
again = L.at().run("mnt.exp.train.fit", lr=1e-3)  # remembered

L.at().pin(model)
print(L.at().rerun(model).outcome)                # reproduced
```

## Install

```bash
pip install "git+https://github.com/oblinger/dvc-dat"
```

Python 3.11 or later. The extras, a clone, running from a shell and the test suite:
[Install, run and test](https://oblinger.github.io/dvc-dat/install/).

## Where next

| You want | Go to |
| --- | --- |
| The whole picture<br>in one figure | [Architecture](https://oblinger.github.io/dvc-dat/DAT%20Architecture/) |
| The ideas, in order | [Concepts](https://oblinger.github.io/dvc-dat/concepts/) |
| To watch it work | [Tutorials](https://oblinger.github.io/dvc-dat/tutorials/) (ten notebooks, outputs kept) |
| One task at a time | [How-to](https://oblinger.github.io/dvc-dat/how-to/) |
| Every function | [API reference](https://oblinger.github.io/dvc-dat/api/) |
| To install<br>or test it | [Install, run and test](https://oblinger.github.io/dvc-dat/install/) |
