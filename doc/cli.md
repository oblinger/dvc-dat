:>> [DAT](DAT.md) → [cli](cli.md) 
# Command Line
The command line, `just run` and `x`: where it finds its config, and every subcommand.

<!-- usage -->
```
run *args              # run TARGET [ARG ...] [KEY=VALUE ...]: a mounted name, a dotted function, a spec
mounts *args           # mounts [PREFIX]: the mounted names, with what each loads to
values *args           # the values matching k=v preds (kind=<short class name> narrows)
value *args            # exactly one value matching the preds
history subject        # every row a subject has held, with each revision's db/by
why name *args         # a value's dependencies, whether they hold at the head, and what moved since the alias's last target
set subject *args      # rows on a subject: k=v a fact, alias=TARGET the name's value (a hash prefix is expanded)
index pred             # declare a pred indexed
bump name part="patch" # bump a version: <module> edits its __version__ in the source; db is the ledger's release (a/b: a ledger clock); minor and major ask for yes
pin name *args         # pin VALUE [recursive=true] [rerun=true]: tag and push the commit behind a value, so its run can be rerun
rerun name             # rerun VALUE: run a pinned value's function again at its tag and compare the hash
reduce name *args      # reduce NAME over=A,B,C [k=v ...]: a reduce function over a set, merging disjoint subsets already reduced
```
<!-- /usage -->

`x TARGET` is `just run TARGET`; the flags `x --info`, `x --version` and `x --help` are in [Commands](#commands).

`just run TARGET` is the one way to run: the `run` recipe of
`dvc_dat.just`, which every project's justfile imports. `x TARGET` is the
same command, two lines of `sh` in `bin/x`: `exec just run "$@"`. There is
no `dat` command any more.

The recipe configures the command line from the nearest `.datconfig.yaml` —
walking up from the working directory — before it runs anything that needs
the namespace; `x --version` and `x --help` need no namespace. It execs the
config's `run:` (your program's main, with its mounts), else the library's
own command line, `python -m dvc_dat`, with no project mounts.

The config's folder is the project's import root: it goes first on
`sys.path` (and on `PYTHONPATH` for the command it execs), so `mypkg.job.run`
means the same thing from every directory under the project, whether or not
`mypkg` is installed.

## Commands

| Command | Does |
|---------|------|
| `x TARGET [ARG ...] [OVERRIDE ...] [-m]` | `Dat.manager.run` of `TARGET` with the overrides applied; with `-m`, once per sweep point. The return value prints on stdout when it is not `None`. |
| `just mounts [PREFIX]` · `x --list [PREFIX]` | Every mounted name that starts with `PREFIX`, with what it loads to. The library mounts `dt` (`dvc_dat.dat_tools`) itself; `x dt.list` is the same command. |
| `x --info` | The version, the dat and artifact folders, the config folder and the `.datconfig.yaml` in force. |
| `x --version` | The version. |
| `x` · `x --help` · `x -h` | The usage message. |

A word in the first position is always a `TARGET`; the commands that ask
the command line about itself are flags. There are no reserved words, so a
target named `list` runs like any other.

## Arguments

`TARGET` is a dotted name resolved by `ns.load` — the running program's
`ns.mount(...)` names first, then the longest importable prefix. A
**template spec** gets the overrides applied: `KEY=VALUE` sets a key, an
undotted `KEY` meaning `dat.kwargs.KEY` (what `x k=v` has always meant) and a
dotted one a path from the spec's root (`dat.title=T`, `model.width=64`); the
fixed arguments become its `dat.args`; the spec creates a dat, which runs. A
**callable** is called with the fixed arguments and the undotted pairs as
keywords; a dotted key on one is an error. A one-segment top-level key has no
spelling.

Every fixed argument and every `KEY=VALUE` value is read as **JSON, else the text exactly as typed** — the one `k=v` grammar of every dat command line (`dvc_dat.do.arg_value`):

```bash
# dat.args [7, True]
x train 7 true

# dat.kwargs epochs=7, lr=0.01
x train epochs=7 lr=0.01

# tags ["a", "b"], cfg {"a": 1}, name "7", seed None
x train 'tags=["a","b"]' 'cfg={"a":1}' name='"7"' seed=null

# not JSON: the string as typed (a word, a date, empty)
x train note=hello start=2026-01-01 note=

# a path into the spec: one leaf, replaced whole
x my_letters dat.title=Quickie
```

An override's value is **spec text**, as in Hydra: `ocr_model=${ns:asset.ocr}`
reaches the spec as that string and resolves when the dat is created
([Expansion](expand.md)); a brace without `$` is text, so `'pattern=\d{3}'`
arrives as `\d{3}`. A keyword passed from Python (`Dat.manager.run(t, k=v)`)
is data and is never resolved.

`--` ends the options, so every word after it is a fixed argument even when
it looks like an override:

```bash
x echo -- --not-an-option
```

The `TARGET` itself is never parsed. `--set` and `--json` were removed in
3.0: a dotted `KEY=VALUE` is the same edit.

## Hydra's override grammar

With `dvc-dat[hydra]` the line also speaks [Hydra's override
grammar](https://hydra.cc/docs/advanced/override_grammar/basic/), parsed by
Hydra's own `OverridesParser`:

| Word | Does |
| --- | --- |
| `+KEY=VALUE` | add a key that is not there (there already: an error) |
| `++KEY=VALUE` | add it or change it |
| `~KEY` | delete it (not there: an error) |
| `KEY=a,b` · `KEY=range(1,3)` · `KEY=choice(a,b)` | under `-m` a sweep, one point per value; without it the text as typed |
| `-m` · `--multirun` | run every point, the product of the sweeps, first override slowest |

The first word that needs the grammar — a `+`, `++` or `~` prefix, or `-m`
(under which a value with a top-level `,` or a sweep function is a sweep) —
sends every override of the line through Hydra's parser, whose values are Hydra's (`'a b'` quoted,
`[a,b]` a list, `{x:1}` a dict). Without the extra that word is refused by
name: `'+epochs=30' needs Hydra's override grammar; install
dvc-dat[hydra]`. A JSON list or mapping (`[1,2]`, `{"a":1}`) keeps its commas
inside, and without `-m` a comma is text (`modules=a,b`), as it always was. Each point is one spec and one dat; on a
ledger each point is one `rev.run`, so a point computed before is a `hit`.

```bash
x cfg.train game=G1 +epochs=30
# 4 dats: G1 and G4, each on two bases
x cfg.train -m game=G1,G4 \
    dat.base=cfg.base_small,cfg.base_large
```

Launcher and sweeper plugins (Submitit, Joblib, Optuna) are not used: the
serial loop over the points is the whole sweeper.

## Options

| Option | Does |
|--------|------|
| `--dry-run` | Print the call this line would make (each point's, with its overrides), without making it; when `TARGET` is a spec, then the spec it would create — its `dat.base` chain merged, the overrides applied, every `${…}` resolved — as YAML. Outside a ledger a `${unique:}` in `dat.name` shows as its first value; the run counts it when it places the dat. |
| `--usage` | Print `TARGET`'s own usage — a `<base>.usage` value, else the spec's `usage` key — else the general usage. |

## With a ledger: `run` evaluates

When the project's names are its ledger's (`namespace: ledger` in its `.datconfig.yaml`),
`x TARGET KEY=VALUE ...` runs
through the ledger: `rev.run` of the ledger function TARGET
names, found if computed before from the same inputs by the same code,
else run and sealed. It prints `hit` or `ran`, the value (its name, else
a hash prefix) and its preds. Otherwise it is the bare run above and
records nothing.

| TARGET | The function and its keys |
|--------|---------------------------|
| a spec file, `.yaml` / `.json` | `main` names it; the other keys are its keys |
| a mounted name | the `@dat.fn` it loads to, or a spec with `main` |
| a dotted name | the `@dat.fn` itself |

```bash
x demo_game.game.cut game=G1 version=1.5.3   # ran, then hit
x model-G1.yaml epochs=9                     # the line's key wins
x model-G1.yaml alias=model/prod             # names the result
```

`alias=NAME` is the run's `path=`: it names the result, and a `Dat`'s
folder is built there. Every other `KEY=VALUE` is the function's key, passed
whole (`kwargs=`), so a key named `seal`, `clean` or `path` reaches the
function and never sets the run's option of that name; the line has no
way to ask for `clean=True`. A dat's run function named directly takes its
keys as `rev.run` keywords, so a key named `seal`, `clean` or `path` is
refused there (exit 1): put it in a spec's `dat.kwargs`. On a dat spec the
overrides edit the spec. A target
that is not a ledger function, and a positional argument, are refused.
It runs in the active ledger, as `Ledger()` opens it: `DAT_LEDGER` (a
name registered on root, or a location), else the file's `default:`.

## Commands: `@dat.command` and `.dat/targets.just`

A function marked `@dat.command` also runs as `just NAME`:

```python
from dvc_dat import dat

@dat.command(args="game=…", help="train the model on one game's tracks")
@dat.fn
def train(rev, *, game: str, path: Path) -> StageDat: ...
```

`args` (at most 24 characters) and `help` (one or two lines of at most
56) are what `just --list` prints; over budget is `ValueError` at import.
A mounted spec is a command by its `command:` key, `true` or
`{args: ..., help: ...}`. A justfile opts in with one line:

```
import 'dvc_dat.just'
import? '.dat/targets.just'
```

`run` then writes `.dat/targets.just` beside the config: one recipe per
mounted command (a mounted function, or a command defined in a mounted
module, named by its function), each `just run TARGET "$@"`, in group
`run`. It is rewritten when older than the config, the justfile or a
mounted source, and `run` says on stderr what it wrote and skipped. A name
the justfile already has is skipped: the hand recipe wins. Anything not
marked stays `just run TARGET`.

## Exit status

| Code | Meaning |
|------|---------|
| `0` | Ran. |
| `1` | The run raised, or the command line was malformed. |
| `2` | `TARGET` does not load. |
| `3` | No `.datconfig.yaml` above the working directory. |

A failed run prints one line on stderr and no traceback. Set `DAT_DEBUG=1` to
get the traceback instead.

## `dvc_dat.just` — `run` and `mounts` in every project

dvc-dat ships `dvc_dat.just` inside the package (`dvc_dat/dvc_dat.just`).
A project links it beside its justfile once and imports it:

```bash
# once, at the project root
uv run python -c 'import dvc_dat, pathlib; print(
  pathlib.Path(dvc_dat.__file__).with_name("dvc_dat.just"))' |
  xargs -I{} ln -s {} dvc_dat.just
```

```
# the project's justfile
import 'dvc_dat.just'
```

`just` finds the justfile walking up from any folder, so `just run` and `x`
work from every directory of the project with no environment activated.
Copy `bin/x` onto your `PATH` for the short form. The `run` recipe:

1. Walks up from the working directory to the nearest `.datconfig.yaml` (it
   stops at `/`; with none found it prints a message and exits `3`).
2. Picks the command — the first of:
   - `$DAT_RUN`,
   - the config's `run:` key,
   - `.venv/bin/python -m dvc_dat`, when `.venv` sits beside the config,
   - `python3 -m dvc_dat`.
3. `exec`s that command with the arguments appended, working directory
   unchanged, and two variables set for it: `DAT_CLI_CONFIG`, the config
   file it found, and `DAT_JUSTFILE`, the justfile (for
   `.dat/targets.just`). A program's own main tests `DAT_CLI_CONFIG` to
   know it was launched by `just run`, and `cli_main()` reads the config
   from it, so the file is found once.

A relative path in the command's first word is relative to the config's
folder.

```bash
# from anywhere in the project
cd any/deep/subfolder && x train epochs=200
```

## The ledger verbs

Below `run` and `mounts`, `dvc_dat.just` carries the ledger's verbs. Each
is one call of [`dvc_dat.ledger`](api/ledger.md),
run from the working directory as `python -m dvc_dat.ledger.recipes VERB
ARGS`, which supplies what a Python caller spells out: the ledger
(`Ledger()`: `DAT_LEDGER`, else the nearest `.datconfig.yaml`'s
`default:`), `by=human:$USER`, a typed `yes` for a minor or major bump,
short kind names and hash prefixes.

| Recipe | Does | The call |
|--------|------|----------|
| `just values [k=v ...]` | every value whose preds match; `kind=` a short class name | `rev.values(**preds)` |
| `just value [k=v ...]` | exactly one; none or several exits 1 | `rev.value(**preds)` |
| `just history SUBJECT` | every row the subject has held, with each revision's `db/by` | `rev.history()` |
| `just why NAME [against=X]` | its dependencies, whether they hold at the head, what moved since the name's last target | `v.matches(rev)`, `v.diff(other)` |
| `just set SUBJECT k=v ... [alias=TARGET]` | rows on a subject; `alias=` points the name at a value (a hash prefix expands) | `t[s, p] = o`, `t.add(s, "db/alias", ...)` |
| `just index PRED` | declares the pred indexed | `t.add("db/pred/PRED", "db/index", "true")` |
| `just bump NAME [patch\|minor\|major]` | a module: its `__version__` in the source; `db` or a `a/b` subject: a ledger clock | `bump_source`, `bump` |
| `just pin VALUE [recursive=true] [rerun=true]` | tag and push the commit behind a value; assert it is rerunnable | `L.at().pin(value, ...)` |
| `just rerun VALUE` | run a pinned value's function again at its tag and compare the hash | `rev.rerun(value)` |
| `just reduce NAME over=A,B,C [k=v ...]` | a `@dat.reduce_fn` over a set of inputs, merging the results of disjoint subsets already reduced; prints the entry and the step (`reduced from:` its accs, `more:`), which `just why` prints too | `rev.reduce(name, over=[...], **keys)` |

A `k=v` value is JSON when it parses, else the text as typed. A refusal
prints `<Error>: <message>` and exits `1`. The interpreter is
`$DAT_PYTHON`, else `.venv/bin/python` beside the justfile, else `python3`.
A project with its own recipe of one of these names (a `run` or `index`
of its own) does not import `dvc_dat.just`; it writes hand recipes calling
the module instead, e.g. `ledger-index pred: python -m dvc_dat.ledger.recipes index "$@"`.

## `run:` in `.datconfig.yaml`

```yaml
dat_folders: data

# the command `just run` hands its arguments to
run: uv run python -m dvc_dat
```

`run` is any command that ends up in `cli_main()`. For a project with no
mounts, the library's own command line will do: `uv run python -m
dvc_dat`, `.venv/bin/python -m dvc_dat`. A project that mounts names points
it at its **own main** — `run: .venv/bin/python -m mypkg.main` — a module
that imports what it needs, makes its `ns.mount(...)` calls and, when
`DAT_CLI_CONFIG` is set, ends with `sys.exit(Dat.cli_main())`, so the shell
runs inside the program's own namespace and the same main is free to do
anything else when run by hand:

```python
if __name__ == "__main__":
    if os.environ.get("DAT_CLI_CONFIG"):   # launched by `just run`
        sys.exit(Dat.cli_main())
    ...                                    # your own main
```

`Dat.cli_main(argv=None, *, config=None)` takes the config as a parameter
instead — a folder or a config file — for a program that runs the command
line on a config it chose: it does
`Dat.manager = DatManager.load_dat_config(config, ns=Dat.ns)`, keeping
the program's mounts. The environment variable is never the way to hand it
one. The library itself never reads the `run` key — it is there so that one
file describes the whole project.
