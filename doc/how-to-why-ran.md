:>> [DAT](DAT.md) → [how-to-why-ran](how-to-why-ran.md) 
# How to find out why a call ran again
At the end you will know which recorded item of a result changed, and so why the same call printed `ran` instead of `hit`.

Needs: a ledger project and the name of a result. The examples continue the [Guide](guide.md): `mean/S1` is the result of `readings.stats.mean` for `sensor=S1`.

A stored result answers a call when the function and its keys are the same and everything the result recorded still holds. One item that moved is a miss, and the function runs.

1. **Ask what moved.** After the run, `just why` compares the new result with the one that had its name before:

    ```bash
    just why mean/S1
    ```

    ```text
    mean/S1: #63348017, matches the head
    dependencies: code eaf83bc0, code/lab 7039c519, fn readings.stats.mean, …
    since #eec2dfb3, its last target: code b12901fd -> eaf83bc0, code/lab 9587fe74 -> 7039c519
    ```

    The last line is the answer: the code changed, and so did the commit of its repository. `nothing moved` there means the two results recorded the same inputs; look at the keys.

2. **Read the item.**

    | Item | What moved | To hit again |
    | --- | --- | --- |
    | `code` | the function's code, or a module it imports | nothing: the old result is of other code |
    | `code/<repo>` | the repository's commit | mount the function: a sandboxed call is judged by the files it loaded, not the commit |
    | `platform` | the machine, its Python or, under the `card` policy, its GPU | choose a memo policy ([How to use a ledger](how-to-ledger.md), step 7) |
    | `<name> db/alias` | a value it loaded by that name now names another | nothing: the input changed |
    | `<subject> <predicate>` | a row it read | nothing: the input changed |

3. **Compare any two results** when the name did not carry over, or the change is older. `diff` gives each item that differs, `(this one's, the other's)`; revision 3 is where the first result was saved:

    ```python
    # why_ran.py
    from dvc_dat import L

    rev = L.at()
    new = rev.load("mean/S1")
    old = L.at(3).load("mean/S1")
    for item, (now, before) in new.diff(old).items():
        if not item.startswith("ref:"):
            print(f"{item}: {str(before)[-12:]} -> {str(now)[-12:]}")
    held = rev.run("readings.stats.mean", sensor="S1", seal="get")
    print("a call now would hit:", held is not None)
    ```

    ```bash
    python why_ran.py
    ```

    ```text
    code: 01fd855754fd -> 3bc07fabcc13
    code/lab: 9587fe74 -> 7039c519
    readings/S1 db/alias: 5b7d627bdb4f -> 6106ef112229
    a call now would hit: True
    ```

4. **Look before you run.** `seal="get"`, the script's last call, answers from the ledger or returns `None`, and never computes. Use it to see whether a long run would start.

Every run is kept, so putting an input back is a hit on the result it gave before, not a third run.

## See also

- Command: [`just why`](cli.md#the-ledger-verbs) 
- API: [same_as, matches and diff](api/ledger.md), under Value Provenance
- Tutorial: [An ETL chain](DAT%20Demos/demo-etl.ipynb), what each change recomputes
- Reference: [Troubleshooting](troubleshooting.md) 
