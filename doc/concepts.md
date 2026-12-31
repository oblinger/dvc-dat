:>> [DAT](DAT.md) → [concepts](concepts.md) 
# Core Concepts
The core ideas of dvc_dat: dats, specs, results and the namespace `ns`.
The record in time — values found by their inputs, `L` and `rev.run` — is the
ledger's: [DAT Ledger](api/ledger.md).

A **dat** is a folder whose `_spec_.yaml` is a complete, argumentless recipe for
itself. `_result_.yaml` holds only what running it produced.

`dvc_dat` has one namespace, `ns`, and one run, `Dat.manager.run`:

```python
from dvc_dat import Dat

ns = Dat.ns   # the namespace shortcut; follows Dat.manager

# a dotted name -> a Python object; the first call builds
# Dat.manager from the nearest .datconfig.yaml
template = ns.load("catalog.experiment")

# fork the template, run the fork
result = Dat.manager.run("catalog.experiment", epochs=200)

# a path -> the dat on disk
dat = Dat.load("runs/2026-09/exp")
```

## Two kinds of name

**Dotted names** (`catalog.experiment`, `os.path.join`) name source code:
templates, functions, constants. `ns.load` resolves them — first against the
names the program mounted with `ns.mount(...)` (in code; the config's `mounts:`
key, `mnt.<prefix>: <root>`, is the ledger's, asserted by `Ledger()` as `db/mount/<prefix>` rows, whose names load as `mnt.<prefix>...`), then by import: the longest importable
prefix of the name is imported and the rest is `getattr`-ed. So any importable
object has a name whether or not it was mounted, and `ns.name_of(obj)` gives the
name that loads back to it.

**Slash paths** (`runs/experiment1`) name dat folders. They are relative to
the dat folder (`dat_folders`, default `data/`) or absolute. `Dat.load(name)`
opens one.

## Arguments fork a spec; they never ride beside it

`Dat.manager.run(template, *args, **kwargs)` does not pass the arguments to a function. It
writes them into a *new* spec — keyword arguments update `dat.kwargs` key by
key, positional arguments replace `dat.args` — creates the dat that spec
describes, and then runs that dat with no call-site arguments at all:

```python
Dat.manager.run("catalog.experiment", 3, epochs=200)

# the new dat's _spec_.yaml carries
#   dat: {args: [3], kwargs: {epochs: 200}}
# and the run is
#   experiment(dat, 3, epochs=200)
```

The consequence is the point: **the spec is the record.** Nothing about the
arguments goes into `_result_.yaml`, and no dat is ever rewritten by a run. A
dat is run once, by the call that makes it; running its recipe again is
`Dat.manager.run(dat.get_spec(), **kwargs)`, a new dat beside it.
`Dat.create(spec, **kwargs)` is the same create with no run.

**Keywords are also expansion variables**. The keywords of `run` and
`create` merge into the spec's own `dat.kwargs` key by key -- the spec's are its
defaults, a keyword wins -- and the stored spec holds the merged `dat.kwargs`. A
template anywhere in the spec, `dat.name` included, reads one as
`${dat.kwargs.name}`, the value the run receives. `dat.preds` maps pred names to such templates; expanded at
create, they are preds the dat carries, sealed onto its value on a ledger:

```yaml
dat:
  name: eval/${dat.kwargs.model}/${dat.kwargs.card}/${dat.kwargs.game}${dat.kwargs.suffix}
  kwargs: {suffix: ""}
  preds: {card: "${dat.kwargs.card}", game: "${dat.kwargs.game}"}
```

`Dat.create(spec, model="v2", card="h100", game="G1")` makes
`eval/v2/h100/G1`, with `dat.kwargs` those three and `suffix: ""`, and the
preds `card: h100`, `game: G1`; `suffix="-short"` on the call makes `eval/v2/h100/G1-short`.

## The seal

A run saves nothing by itself. Every `dat.save()` writes `_result_.yaml` and
stamps `dat.sha256`, the hash of the dat's content (see [The run](#The%20run) 
for what is not content); the save that counts **seals** the dat, after
which a second `save()` and any later run of it are refused. Inside the dat's own run a save is a checkpoint — a crash leaves
something readable — and asks for the seal, which comes when the run returns,
with the whole record. A save anywhere else — a data folder filled by hand, or
a run's results saved after it returned — seals at once and adds the
dependency `$MANUAL`: well defined, but what it was made from is not fully
recorded. At the seal the dependency map keeps its roots only: an entry that
another entry already depends on is dropped. The manager reads each entry's own
list through `DatManager.below(name)` and each input's standing through
`DatManager.standing_of(name)`, both by loading the dat; a manager that holds a
dat's record elsewhere (a ledger) overrides those two and nothing else.

## The run

A dat is its functional content: the recipe in `_spec_.yaml`, the files the
run wrote, and `_result_.yaml`. The run that made it is a **sub-dat**,
`run/` inside the dat, made fresh by every run (a rolling dat's is
replaced each time it runs). Its results hold the execution: `dat.run_at`,
`dat.run_time`, `dat.host`, `dat.pid`, `dat.code` (the branch, commit and
dirty flag of the git checkout holding the code's source, dirty too when the
function's own file is untracked, blind to paths its `.gitattributes` marks
`dat-noncode`; nothing outside a checkout), `dat.run_rev` (on a ledger, the `<ledger>@<rev>` it ran against) and `dat.content`, the `dat.sha256` the run sealed. Its `work/` is
the run's scratch, and the working directory while the code runs: a file the
code writes without naming a place lands there. The working directory belongs
to the whole process, so one process runs one dat at a time: running dats in
several threads of one process is not supported. Two overlapping runs move
each other's working directory: a relative path lands in the other run's
`work/`, and the process can be left in one after both end. Use a process per
run; a run nested inside another, on its thread, is fine. `dat.run` is the sub-dat
(`None` for a dat filled by hand).

The run is **not content**. `dat.sha256` leaves `run/` out, as it leaves out
every dat inside the folder, a repo inside a repo, and it leaves
`dat.name` out of the spec, since the name is where the dat is, not what it
is. So two runs of one recipe hash the same when the code is functional —
on two machines, at two paths, on two days — and a dat that hashes
differently from its twin wrote something undeclared, which is usually
sitting in `work/`. Dependencies key on the hash, so nothing can depend on a
run: a run loaded inside a recording is recorded `unsealed`, as any dat
without a hash is. A run sub-dat carries `dat.standing: sealed` once it has
finished and no `dat.sha256` of its own (its scratch may be large).
`dat.hash: functional` in `_result_.yaml` names the rule, the only one: a dat
written before 3.0 is not read as one (its 2.x hash does not verify, and a run
record in its own results is not its run).

## Standing: how far a dat can be relied on

Every save stamps **`dat.standing`**, how far the dat can be relied on:

| Standing | Means |
|----------|-------|
| `rolling` | saved again at will, never frozen — a game whose annotations get corrected |
| `open` | a checkpoint, or a run that read an open dat: may still change |
| `sealed` | frozen |
| `referenceable` | frozen, made by clean committed code from referenceable inputs only |

The seal earns the least standing of its inputs — a rolling input counts as
sealed, an artifact and a hand seal's `$MANUAL` as referenceable — capped at
`sealed` when the run's code (`dat.run`'s `dat.code`) was dirty or outside a
git checkout. An input that
was open is recorded `unsealed` and keeps the run open for good: its `save()`
writes, never seals. `Dat.standing(name)` reads it from the files without
building anything; `None` means nothing is stored under the name.

In a spec, `dat.standing` is a demand. `rolling` declares a dat that never
freezes (the spec never changes, so neither does the declaration).
`referenceable` makes anything less an error: a load of an input that is not
referenceable raises there, dirty code raises before the run starts, and a
seal that would earn less raises instead of writing. With no `dat.standing`
the dat takes what it earns. Outside a run anything loads.

**The verifying load.** `load(name, verify=True)` (or `verify: true` in
`.datconfig.yaml`, or `DatManager(..., verify=True)`) re-hashes what it hands
back and raises when the bytes are not the ones sealed — for storage that can
corrupt or transfer a folder.

**A created dat's spec never changes.** There is no method that rewrites
`_spec_.yaml`. To try a variation, make a new dat from an edited copy of the
spec. `merge_dicts` is the same zipper merge `dat.base` uses:

```python
from dvc_dat import Dat

ns, merge_dicts = Dat.ns, Dat.merge_dicts

# d's dat.name is its path template; increment lands beside it
spec = merge_dicts(d.get_spec(),
                   {"dat": {"target_exists": "increment"},
                    "run_template": {"lr": 0.01}})
Dat.create(spec=spec)
```

Edit the dict *before* instantiating whenever you can: `ns.load` a template,
change it, then `Dat.create` it. There is no `fork` method; a consumer that
wants one defines it over `merge_dicts`.

For in-place iteration — profiling, report tuning, a `dev` dat you squash every
run — give the spec a fixed `dat.name` and `target_exists: overwrite`. The
running code then has to cope with output files that already exist.

## Nothing is found by the shape of its path

A dat's location carries no meaning the library relies on. Metadata lives in the
spec and in the results, and a consumer finds dats by querying their contents,
never by parsing a path.

## The manager is the world; `Dat.manager` is the default one

A **world** is a `DatManager`: a list of dat folders and the namespace that
names things in them. A manager owns its `ns` — a `Namespace` bound to it, carrying
its mounts and its `load` — and everything the manager does (a
dotted spec, `dat.base`, `${…}` resolution, resolving a name to a folder, every
run) goes through that `ns` and no other. Running is the manager's own
`m.run(...)`; its folders are its own business.

```python
from dvc_dat import Dat, DatManager

# a world on a list of folders; nothing is read from disk
m = DatManager(dat_folders=["/work/dats"])
m.ns.mount(folder="catalog", at="catalog", relative_to=root)
m.run("catalog.experiment", lr=0.5)  # created and run inside m
m.load("runs/experiment1")           # searched in m's folders
m.ns.expand_spec(spec)               # dat.base merged, ${…} resolved
```

The constructor is keyword-only and `dat_folders` is a required list: all are
searched by name, in order, and the first is where new dats are made. A
string is a `TypeError`.

`DatManager.load_dat_config(start=None)` is the other way to build one: it
walks up from `start` (default the working directory) to the nearest
`.datconfig.yaml`, resolves its folders against the file's folder, puts that
folder first on `sys.path`, and returns a new manager.

**`Dat.manager` is the process's default world** — a plain class attribute.
`import dvc_dat` touches no filesystem; the first read of `Dat.manager` (a
`Dat.manager.run(...)`, a `Dat.load`, any use at all) fills it with
`DatManager.load_dat_config()`. `Dat.create` / `Dat.load` trampoline to it,
every subclass shares it (`Run.manager is Dat.manager`), and the
module-level `ns` forwards to `Dat.manager.ns`, whichever manager that is.
Nothing in an ordinary program configures anything:

```python
from dvc_dat import Dat

# finds .datconfig.yaml on the way
Dat.manager.run("mypkg.train.baseline", lr=0.5)
```

To replace the default world, assign it. Mounts belong to the namespace
they were made on, so a replacement that should keep them adopts the
default `ns`, which also makes it the default:

```python
from dvc_dat import Dat, DatManager

ns = Dat.ns

Dat.manager = DatManager.load_dat_config(project_root, ns=ns)
Dat.manager = Store(dat_folders=["/work"], ns=ns)   # a subclass
```

A manager takes no class: `m.create(spec)` and `m.load(name)` build the class
the spec's `dat.kind` names. `Run.load(name)` and `Run.create(...)` are the
typed forms on the default world — the result is a `Run`, or a `TypeError`.

`m.run(target, ...)` is the one way to run a dat outside a ledger: a spec or
its name is forked, created and run, a callable is called; a `Dat` is
`TypeError` (run its spec, `m.run(dat.get_spec())`). It is fixed; a project wanting other run machinery subclasses the
manager, not `Dat`. Every run in a world goes through the manager's private
`_execute(dat)`: `m.run(...)`, each `m.run(...)` a running function makes,
and a ledger's dat runs land there, so a subclass of `DatManager` that
overrides `_execute` and calls `super()._execute(dat)` wraps every run.

A bare `Namespace()` is a namespace with no world: it mounts and loads, and a
manager built with `ns=` adopts it. It is not callable.

The command line (`just run`) needs no special handling (see
[Command Line](cli.md)); a long-lived service that starts in one directory
and works in another should assign `Dat.manager` explicitly rather than
depend on where the process happened to launch.

## Artifacts

An **artifact** is a file or folder stored in the manager's artifact folder —
hashed, write-once, with a `_art_.yaml` sidecar beside it (`type`, `names`,
`payload`, `sha256`, `size`, `saved_at`). A file is hashed as its bytes, a
folder as the sorted `relpath\0sha256` lines of its files.

```python
# returns the URN, "sha256:9f3c..."
urn = Dat.save_artifact("/tmp/G1.mp4", type=VideoClip,
                        name="games/G1/video")
clip = Dat.load_artifact("games/G1/video")   # VideoClip(path)
clip = Dat.load_artifact(urn)                # the same, by URN
# no type, no name: it loads as a Path, by its URN only
Dat.save_artifact("/tmp/lock.json")
```

`Dat.save_artifact` and `Dat.load_artifact` forward to the default world's
`save_artifact(source, *, type=None, name=None, link=False)` and
`load_artifact(name, *, verify=None)`, `name` a name or a
URN; `Dat.load` stays a dat's, and `dat.save()` a
dat's seal. `save_artifact` returns the artifact's
URN, `sha256:<hex>`. **The type** is what `load_artifact` hands the payload's path
to: a class or callable, recorded by its dotted name, or that name as a
string — anything `ns.load` resolves. A factory that cannot be imported (a
lambda, a closure) is mounted once, `m.ns.mount(value=fn, at="video.clip")`,
and named `type="video.clip"`. With no type, `load_artifact` returns the `Path`.
Nothing is registered. **The name** is any relative path, and carries no
type; changing what a thing is never means renaming it. A name is held once
— an existing one is `FileExistsError`, with no overwrite and no increment.
With no name the artifact answers to its URN only.

A file lands at `<art_folder>/<name>/<basename>`, a folder's contents at
`<art_folder>/<name>/` (`sha256/<hex>/` with no name). **Bytes already stored
are not stored again**: saving them under a new name adds that name as a
second key and copies nothing; the same hash with a different byte size is
refused. The stored bytes keep one type and one file name: a second name
saved with no type takes the first save's type and payload file name, so a
load of it hands the payload to that type rather than returning a `Path`. A
type other than the first save's, or any type when that save had none, is
`ValueError`.
`load_path(name)` returns the payload's path — or a dat's folder —
and builds nothing, recorded like a `load`.

**One namespace, one index.** Dats and artifacts share one namespace: a name
held by one is refused to the other, and a name found in both is a
`ValueError`. `load_artifact`, the manager's `load` and `load_path`, `exists` and `standing` take a name or a
URN. The store keeps one index file, `_index_.json` in the artifact folder
(`index:` in `.datconfig.yaml` moves it), keyed by every artifact name and
every `sha256:` URN — an artifact's, and each saved dat's current hash. It is
written through a lock and a rename, so it is never torn; `m.reindex()`
rebuilds it from the folders. Two dats with equal content share one hash and the index keys it to one of them; a URN the index misses is looked for in the dat folders (each saved dat's stored hash, nothing re-hashed) and re-keyed to the first dat holding it, so deleting one twin never strands the other, and only a URN no saved dat holds is `KeyError`. A named artifact's folder is found without it.
A store written before 2.14 is not read: an `art:` name is a plain name, and a
2.13 sidecar's single `name` is no key.

The artifact folder is `art_folder:` in `.datconfig.yaml`, else `art/`
beside the config file — a sibling of `data/`. The artifact folder and the
dat folders never nest (that is a `ValueError`). A `DatManager` built by hand
with no `art_folder` holds no artifacts: `save_artifact` raises `RuntimeError`, and
its index lives in the first dat folder.

## Dependencies by capture

Every load goes through a manager, so a run's inputs are whatever it
loaded. A run calls the function inside `m.recording(dat)`, and every
`load` (and `save_artifact`) inside that block lands in `dat.dependencies` in
`_result_.yaml`, name to hash. A dat's hash is its `dat.sha256`, the
content hash its seal stamps over the whole folder — `unsealed` for a dat
still open — and `dat.verify()` tells you whether an input is still exactly
what the run saw. A nested `Dat.manager.run()` records its own loads, and
the outer run records the inner dat as one entry, by its final hash. A load that reaches
around the manager is not a dependency unless the run says so:

```python
m.record_dependency("https://example.com/weights", "sha256:...")

# the same capture outside a run -- a builder gathering a dat's inputs
with m.recording(dat):
    cfg = m.load_artifact("assets/lock")   # recorded in dat
```

Recording is per thread and per task (a `contextvars` stack), so two
`recording` blocks at once never mix their maps. Runs still take one process
each: they share the working directory ([The run](#The%20run)).

## Templates: `dat.base`

`dat.base` names a spec to inherit from — or a **list** of them, merged left to
right with later entries winning, so a dat can inherit from a DAG of specs.
Lists of named entries (`stages: [{name: detect, …}, …]`) merge by `name`,
so a child names only the entries it changes, adds or removes
(`{name: X, remove: true}`); see [Spec Format](spec-format.md).
Resolution is recursive and happens before the spec is written, so `dat.base`
never appears in a stored spec: what is on disk is the whole recipe.

## References: the `${…}` grammar

Any string in a spec may carry `${…}` references, OmegaConf's grammar.
`Dat.create` resolves them once, with the same moment and count the folder
got, and writes the result: `get_spec()` returns the stored values, and
nothing is resolved on read. Resolving a single string is a method of a
namespace, `ns.expand(text, **vars)`, so each namespace (`Dat.ns`,
`manager.ns`, `rev.ns`) resolves `${ns:…}` through its own names.

```python
from dvc_dat import Dat

ns = Dat.ns

# 'runs/2026-09/exp'
ns.expand("runs/${now:%Y-%m}/exp")

# 'runs/G7/exp': a keyword is a top-level node
ns.expand("runs/${game}/exp", game="G7")
```

- `${a.b}` is a **node** of the spec, an absolute path (`${dat.kwargs.game}`)
- `${ns:a.b}` resolves through the namespace's `load`; a function is
  called (`${ns:meta.commit}`), and `${ns:meta.tag, v, 2}` calls it with literals
- `${now:%Y}`, `${unique:}`, `${cwd:}` are the built-ins; `\${` is a literal `${`
- a brace without `$` is plain text
- `expand` always returns a string; in a spec, a value that is *exactly* one
  reference is replaced by the **object** it names

The base install expands `${unique:}` alone; the rest needs `dvc-dat[expand]`.
The whole grammar, the tiers, `${unique:}` and the clock's zone:
[Expansion](expand.md).

## Validation

`Dat.validate_spec(cls, spec) -> spec` is a classmethod hook called by both
`create` and `load`, on the class the spec names. The default checks the shape
every dat relies on. A subclass overrides it to check its own:

```python
class Experiment(Dat):
    @classmethod
    def validate_spec(cls, spec):
        spec = super().validate_spec(spec)
        Model(**spec)   # your schema library, your dependency
        return spec
```

The library itself validates with no schema library at all.

## Configuration: `.datconfig.yaml`

```yaml
# where dats live: one folder, or a list -- the first is where new dats
# are created, all are searched when a dat is loaded by name
dat_folders: data

# where artifacts live, beside the dat folder, never inside it
# (default: art)
art_folder: art

# the store's index of names and sha256: URNs
# (default: _index_.json in the artifact folder)
index: art/_index_.json

# re-hash every load against its stored sha256 (default: false)
verify: false

# optional: the DatManager subclass to build, dotted; its own
# CONFIG_KEYS are allowed here and reach its constructor
manager: mylab.store.Store

# the command `just run` hands its arguments to (see cli.md):
# your program's main: imports what it mounts, calls Dat.cli_main()
run: .venv/bin/python -m mypkg.main
```

Those six keys, with the ledger's six — `root`, `default`, `mounts`, `backends`,
`cache`, `namespace` — are the whole file, plus any key the named `manager` class lists
in its `CONFIG_KEYS`; an empty file is a complete config.
An unrecognized key is an error naming the file, the key and the known keys —
a typo is never silently ignored. The config's folder is the project's import
root: `load_dat_config` puts it first on `sys.path`, so the project's own
modules resolve from any working directory, installed or not.

The file is found by walking up from the working directory, or from the path
given to `DatManager.load_dat_config(start)`; it is the one config file, with
no override file beside it. `DAT_FOLDERS` / `DAT_ART_FOLDER` in the
environment win over it; `DAT_FOLDERS` names one folder (its value is not split). `run` is
read by the `run` recipe of `dvc_dat.just` only (`DAT_RUN` overrides it
there). The recipe hands its child the config it found as `DAT_CLI_CONFIG`,
which `cli_main()` alone reads.

See [Mounts](mount-commands.md) for what a program can mount.

## See Also

- [Spec Format](spec-format.md) — `_spec_.yaml` and `_result_.yaml` reference
- [Mounts](mount-commands.md) — names that are not imports
- [Command Line](cli.md) — `just run`, `x`, and `dvc_dat.just`
- [API Reference](api/index.md) — every public class and function
