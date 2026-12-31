:>> [DAT](DAT.md) → [how-to-copy](how-to-copy.md) 
# How to copy a result to another ledger
At the end a result made on a trial ledger is on a second one, with its inputs and its provenance, and answers the same call there.

Needs: both ledgers open from one machine, and the code's checkout, here a package `steps` with a `@dat.fn` named `total` in `steps/fns.py`. To read one ledger from another machine you need no copy: [How to use a ledger](how-to-ledger.md), step 5.

1. **Make the result**, here on a ledger in the folder `trial`:

    ```python
    # c1_trial.py
    from dvc_dat.ledger import Ledger, Value

    L = Ledger("trial", create=True)
    Value.Blob([1, 2, 3]).seal(L, name="data/a")
    v = L.at().run("steps.fns.total", name="data/a", path="total/a")
    print(v, "=", v.obj)
    ```

    ```bash
    PYTHONPATH=. python c1_trial.py
    ```

    ```text
    total/a = 6
    ```

2. **Copy it in a transaction of the ledger that receives it.** `deep=True` brings every input too, and theirs:

    ```python
    # c2_copy.py
    from dvc_dat.ledger import Ledger

    trial = Ledger("trial")
    results = Ledger("results", create=True)
    v = trial.at().load("total/a")
    with results.transaction(by="human:me", why="keep the trial") as t:
        t.copy(v, deep=True, safe=False)

    rev = results.at()
    back = rev.load("total/a")
    print(back, "=", back.obj, "from", rev.load("data/a").obj)
    print("same subject:", back.subject == v.subject)
    print("copied from:", rev[back.subject, "db/copied-from"])
    again = rev.run("steps.fns.total", name="data/a")
    print("hit:", again.subject == v.subject, " revision:", results.at().id)
    ```

    ```bash
    PYTHONPATH=. python c2_copy.py
    ```

    ```text
    total/a = 6 from [1, 2, 3]
    same subject: True
    copied from: trial@3
    hit: True  revision: 1
    ```

    The value keeps its identity, the copy says where it came from, and the same call on the new ledger is a hit: nothing ran.

Choose what comes along:

| Call | What is copied |
| --- | --- |
| `t.copy(v, safe=False)` | the value alone; loading an input by name on the new ledger is a `KeyError` |
| `t.copy(v, deep=True, safe=False)` | the value and all its inputs |
| `t.copy(v)` | the value, and the inputs whose own ledger will not last as long as this one |

The last, the default, compares how long each ledger is meant to live, which the root ledger declares. With no declaration it refuses:

```text
NotCopied: safe reads ledger results's lifetime on the root ledger, …
```

Write one row per ledger on root, `(ledger/<name>, ledger/lifetime, permanent|archival|transient)`, or pass `safe=False`. A copy lands whole in one revision or not at all.

## See also

- API: [Copying](api/ledger.md#copying), the full rules, `skip` and `rerunnable`
- Concepts: [Many ledgers](api/ledger.md#many-ledgers) and the root ledger's registry
- Reference: [Troubleshooting](troubleshooting.md) 
