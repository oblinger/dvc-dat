---
hide:
  - navigation
  - toc
---
# DVC-DAT

<div class="front-hero">
<p class="front-headline">Every result remembers how it was made.</p>
<p class="front-lede">A ledger for Python work: each result is stored with the exact code and inputs that produced it.</p>
<p class="front-buttons">
<a class="md-button md-button--primary" href="DAT%20Demos/demo-rerunning/">See it work</a>
<a class="md-button" href="https://github.com/oblinger/dvc-dat">Read the code</a>
<a class="md-button" href="tour/">Take the tour</a>
</p>
</div>

<div class="front-cards">
<div class="front-card">
<p class="front-card-q">Where did this number come from?</p>
<p>Every result names the code and inputs that made it, down to <a href="api/ledger/#the-execution-environment">the bytes of each module it loaded</a>.</p>
</div>
<div class="front-card">
<p class="front-card-q">What did we know last month?</p>
<p>Nothing is overwritten. Read the whole record as it stood at any past revision.</p>
</div>
<div class="front-card">
<p class="front-card-q">Can I get it again?</p>
<p>One call rebuilds a result at its own commit and says whether it reproduced.</p>
</div>
</div>

<p class="front-terms"><strong>ledger</strong>: an append-only database of facts; every write is a new revision, and nothing is overwritten.<br>
<strong>dat</strong>: a folder that is its own recipe: its spec, the files a run wrote, and its result.</p>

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

An illustration: `my-experiments` stands for your own git repository, with a remote, whose package `exp` is
importable and has a `__version__`, and whose `exp/train.py` holds a function `fit(rev, *, lr: float) -> dict`
marked `@dat.fn`. The [Rerunning](DAT%20Demos/demo-rerunning.ipynb) notebook runs the same steps end to end.

Install from GitHub (dvc-dat is not on PyPI yet):

```bash
pip install "git+https://github.com/oblinger/dvc-dat"
```

<div class="front-facts">
<p>Plain Python functions in a git repository, each marked with one decorator.<br>
A folder on your disk, or Postgres for a team.<br>
No service to run, no pipeline language to learn.</p>
<p><strong>Good for</strong> experiments, evaluations and data pipelines where a number has to be traced and rebuilt.<br>
<strong>It is not</strong> a dashboard and not a job scheduler.</p>
<p>dvc-dat does not use or require <a href="https://dvc.org">DVC</a>. Its first versions stored dat folders with DVC's command line, and the name stayed.</p>
</div>

<p class="front-nav">
<a href="DAT%20Architecture/">Architecture</a> ·
<a href="concepts/">Concepts</a> ·
<a href="tutorials/">Tutorials</a> ·
<a href="how-to/">How-to</a> ·
<a href="api/">API</a> ·
<a href="install/">Install</a>
</p>
