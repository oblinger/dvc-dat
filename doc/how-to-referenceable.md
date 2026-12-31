:>> [DAT](DAT.md) → [how-to-referenceable](how-to-referenceable.md) 
# How to find out why a dat is not referenceable
At the end you will know which step of a chain, or which edit, kept a dat at `sealed`, and will have rebuilt it as `referenceable`.

Needs: a project whose code is in a git checkout, and the dat's name. The examples are a two-step chain in `steps.py`: `fit` loads the dat `clean`.

A dat earns the least standing of its inputs, and `sealed` at most when its own code had uncommitted changes or was outside git ([Standing](concepts.md)). So the cause is always one of two things, at some depth: the code of a run, or an input that already fell short.

1. **Ask for the standing.** It is read from the files; nothing runs.

    ```bash
    python -c "from dvc_dat import Dat; print(Dat.standing('fit'))"
    ```

    ```text
    sealed
    ```

2. **Walk the chain.** A dat records its inputs in `dat.dependencies` of `_result_.yaml`, and the code of its run in `dat.code` of `run/_result_.yaml`:

    ```python
    # why_standing.py
    import sys

    from dvc_dat import Dat


    def show(name, indent=""):
        dat = Dat.load(name)
        code = dat.run and dat.run.get_results()["dat"].get("code")
        if dat.run is None:
            made = "made by hand"
        elif code is None:
            made = "code outside a git checkout"
        else:
            made = f"code at {code['commit'][:8]}" + (
                ", dirty" if code["dirty"] else "")
        print(f"{indent}{name}: {Dat.standing(name)}; {made}")
        deps = dat.get_results().get("dat", {}).get("dependencies") or {}
        for dep, sha in deps.items():
            if sha == "unsealed":
                print(f"{indent}  {dep}: was open when it was read")
            elif not dep.startswith(("$", "sha256:")):
                show(dep, indent + "  ")


    show(sys.argv[1])
    ```

    ```bash
    python why_standing.py fit
    ```

    ```text
    fit: sealed; code at da9da029
      clean: sealed; code at da9da029, dirty
    ```

    `fit` ran from committed code; it is `sealed` because `clean` is, and `clean` was built with an edit in the tree.

3. **Fix the deepest line that falls short.**

    | The line says | Do |
    | --- | --- |
    | `dirty` | Commit, or undo the edit |
    | `outside a git checkout` | `git init`, add and commit the code |
    | `was open` | Save that input first; a dat that read it while open stays open |

    An edit that cannot change a result, such as a note under `doc/`, need not count: a `.gitattributes` line `doc/** dat-noncode` leaves those paths out of the check.

4. **Rebuild from there down.** A sealed dat never changes standing, so the input and everything made from it are run again, here from specs with `target_exists: overwrite`:

    ```python
    # build.py
    import sys

    from dvc_dat import Dat

    for name in sys.argv[1:]:
        Dat.manager.run({"dat": {"name": name, "do": f"steps.{name}",
                                 "target_exists": "overwrite"}})
        print(name, Dat.standing(name))
    ```

    ```bash
    python build.py clean fit
    python why_standing.py fit
    ```

    ```text
    clean referenceable
    fit referenceable
    fit: referenceable; code at da9da029
      clean: referenceable; code at da9da029
    ```

5. **Demand it next time.** `dat.standing: referenceable` in the spec refuses before the work is done: dirty code raises before the run starts, and an input that falls short raises at its load.

    ```yaml
    dat:
      do: steps.fit
      standing: referenceable
    ```

**A new file git does not track is not reported as dirty.** `git add` and commit a new module before a run you mean to keep, or the recorded commit will not contain it.

## See also

- Concepts: [Core Concepts](concepts.md), its section Standing
- Reference: [Spec Format](spec-format.md), where each `dat.` key is described
- Tutorial: [Dats and dependencies](DAT%20Demos/demo-dats.ipynb) 
- Reference: [Troubleshooting](troubleshooting.md) 
