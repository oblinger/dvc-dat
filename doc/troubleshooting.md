:>> [DAT](DAT.md) → [troubleshooting](troubleshooting.md) 
# Troubleshooting
What each refusal means, what to change, and the command that shows it is fixed.

Search this page for the words of your message. `…` stands for a path or a hash; the rest is the text as printed. From a shell a failed run prints one line; `DAT_DEBUG=1 just run …` adds the traceback when the run itself raised. A message starting `In {…}:` names the spec that was being run; the cause is what follows it.

## The command line

### No config found
```text
run: no .datconfig.yaml in … or any parent
```
**Cause:** no project at or above the working directory (exit 3). <br>**Fix:** `cd` into the project, or create the file at its root; an empty one is a complete config. <br>**Confirm:** `x --info` prints the config in force.

### The `run:` program is not there
```text
run: …/.venv/bin/python is not an executable
run: nosuchpython is not on PATH
```
**Cause:** the first word of the config's `run:` (or of `DAT_RUN`) is not a program here; a relative path is relative to the config's folder. <br>**Fix:** create the environment, or correct `run:`. <br>**Confirm:** `x --version`

### Cannot load the target
```text
run: cannot load 'job.trian.spec': module 'job' has no attribute 'trian'
```
**Cause:** the name does not import (exit 2): a typo, or a module outside the config's folder, which is the import root. <br>**Fix:** correct the name, or mount what is not importable ([Mounts](mount-commands.md)). <br>**Confirm:** `just mounts job` for a mounted name; `python -c "import job.train"` at the root for an import.

### An option or an override is refused
```text
run: unknown option '--b=2'; keyword arguments are written KEY=VALUE
run: '+epochs=3' needs Hydra's override grammar; install dvc-dat[hydra]
run: a dotted key, +, ++ or ~ edits a template spec; 'job.train.add' is function
```
**Cause:** keywords take no dashes; `+`, `++`, `~` and `-m` belong to an extra; a plain function has no spec for a dotted key to edit. <br>**Fix:** write `b=2` and `epochs=3`, which work on every install, or install the extra ([Installation](install.md#installation)); for the last, pass undotted keywords or run a spec whose `dat.do` names the function. <br>**Confirm:** the same line with `--dry-run` prints the call it would make.

## The config file

### An unknown or a removed key
```text
….datconfig.yaml: unknown config key(s) ['dat_folder']; known keys are [...]
….datconfig.yaml: 'ledger:' was removed in dvc-dat 2.63: write 'root: …' and …
```
**Cause:** a misspelt key, or a config written for an older release (`ledger:`, `ledgers:`, `stores:` and a `.datconfig.override.yaml` are each refused). <br>**Fix:** use a key the message lists, or the replacement it names ([Configuration](api/core.md#configuration)). <br>**Confirm:** `x --info`

## Creating, running and saving a dat

### The folder exists
```text
DAT: Create failed, dir '…/runs/fit' exists
```
**Cause:** the spec's `dat.name` is fixed and its folder is there. <br>**Fix:** `dat.target_exists: increment` makes a new one beside it, `overwrite` replaces it, `use` returns it; or put `${unique:}` in the name ([Spec Format](spec-format.md)). <br>**Confirm:** run it twice.

### The folder is half-made
```text
dat.target_exists use: '…' is half-made (it has a run that never finished): …
```
**Cause:** the run that made the folder failed, or is still going in another process. <br>**Fix:** if none is running, delete the folder or use `overwrite`. <br>**Confirm:** the same call returns the dat.

### The dat is sealed
```text
save: <Dat: runs/strict_2> is sealed; a dat is saved once
```
**Cause:** a finished dat never changes; running it again is refused the same way. <br>**Fix:** make a new one from its recipe, `Dat.create(dat.get_spec())`, under another name; for a dat saved at will, `dat.standing: rolling` in its spec. <br>**Confirm:** `Dat.standing(name)`

### The spec demands `referenceable`
```text
run: … demands dat.standing: referenceable, and the code of <function fit …> is dirty
run: … demands dat.standing: referenceable, and the code of <function fit …> is outside a git checkout
<Dat: …> demands dat.standing: referenceable, and 'c/dirty2' is sealed
```
**Cause:** the code, or an input, falls short of what the spec demands. <br>**Fix:** [How to find out why a dat is not referenceable](how-to-referenceable.md). <br>**Confirm:** `Dat.standing(name)` is `referenceable`.

### The artifact's bytes have another type
```text
save_artifact: these bytes are stored at 'video/G1' with type None, not 'clips.VideoClip'
```
**Cause:** equal bytes are stored once, with the type of their first save; that save had another type, or none. <br>**Fix:** save them with no `type=`, and build the object from the path: `VideoClip(Dat.manager.load_path(name))`. <br>**Confirm:** the `type:` line of `_art_.yaml` in the folder the message names.

### No dat of that name
```text
KeyError: "LOAD_DAT: Could not find <'runs/nosuch'> as absolute, as a mounted dat, or in ['…/data']"
```
**Cause:** the folders listed hold no such dat. <br>**Fix:** correct the name, or add its folder to `dat_folders`. <br>**Confirm:** `Dat.load(name)` returns it.

### The hash does not match
```text
ValueError: load: dat '…' hashes to sha256:…, not its stored sha256:…
```
**Cause:** with `verify: true`, a file of a sealed dat was added, removed or edited. <br>**Fix:** restore the file, or run the recipe again as a new dat. <br>**Confirm:** the load succeeds.

### The dat's class is gone
```text
ImportError: dat.kind 'gone.Cls': no module of it can be imported
```
**Cause:** the class moved, or its package is not installed here. <br>**Fix:** make that module importable. <br>**Confirm:** `python -c "import gone"`

### A `${…}` or `{…}` in a spec is refused
```text
expand_spec: the spec holds a `${...}` reference other than ${unique:} and omegaconf is not installed; …
dat.name '{YYYY}/x': {YYYY} is the `{…}` grammar retired in dvc-dat 3.0; write ${now:%Y} …
```
**Cause:** the base install fills `${unique:}` alone; the second spec is from before 3.0. <br>**Fix:** install the `expand` extra ([Installation](install.md#installation)); write the new spelling ([The ${…} grammar](expand.md)). <br>**Confirm:** `x TARGET --dry-run` prints the resolved spec.

## Opening a ledger

### No ledger found
```text
LedgerError: no ledger: DAT_LEDGER unset and no .datconfig.yaml in …
LedgerError: no active ledger: DAT_LEDGER unset and … names no 'default:'; …
LedgerError: no ledger at …
```
**Cause:** in turn: outside a project; in one that does not say which ledger is yours; a folder with no `ledger.db`, since opening never creates. <br>**Fix:** `cd` into the project; `export DAT_LEDGER=<name>`, or `default: root` in a solo project's config; correct the path. `Ledger(create=True)` makes a new one. <br>**Confirm:** `python -c "from dvc_dat import L; print(L.at())"`

### The name is not registered
```text
DAT_LEDGER=games: 'games': no such ledger on the root ledger's registry (…) or set in this process: root
```
**Cause:** the root ledger lists no ledger of that name; the names there are end the message. <br>**Fix:** use one of them, or register it ([Many ledgers](api/ledger.md#many-ledgers)). <br>**Confirm:** `python -c "from dvc_dat import ledgers; print(list(ledgers))"`

### Postgres: no cache folder
```text
ledger postgresql://…: no cache folder for its values' bytes; set DAT_CACHE=<folder>, or …
```
**Cause:** a Postgres ledger holds rows, not bytes, so each machine names a folder for them. <br>**Fix:** set `DAT_CACHE`, or `cache:` in the config. <br>**Confirm:** `python -c "from dvc_dat import L; print(L.at())"`

### No values backend
```text
no values backend for scheme 'gs' (gs://…): registered: file; call register_values('gs', factory), …
```
**Cause:** only `file://` is built in. <br>**Fix:** list the module that registers the scheme under `backends:` ([Backends](api/ledger.md#backends)). <br>**Confirm:** seal a small value.

## Writing to a ledger

### The object is a number
```text
TypeError: a ledger object is a str, a JSON dict or list, or a Ref; not int (3): a number is its string, say '3'
```
**Fix:** write `"3"`. <br>**Confirm:** `just history SUBJECT` shows the row.

### An undeclared pred
```text
Undeclared: 'season': not a pred of … (@ledger_class(preds=()))
```
**Cause:** the value carries a pred its class does not declare. <br>**Fix:** add it to the class's `@ledger_class(preds=...)`. <br>**Confirm:** `just values season=…` finds the value.

### The row belongs to a sealed value
```text
Exists: … is sealed: 'db/kind' is one of its own predicates, written once (add refused); …
```
**Cause:** a sealed value's own rows are never rewritten. <br>**Fix:** seal a corrected value and give it the name ([How to use a ledger](how-to-ledger.md), step 6). <br>**Confirm:** `just history NAME` shows both.

### The bytes changed after the seal
```text
SealBroken: Blob sealed at …: its bytes changed since; seal a new value (or seal with keep=True to keep the bytes)
```
**Cause:** the object or folder was edited between `v.seal()` and the save. <br>**Fix:** seal a new value; next time, `v.seal(keep=True)`. <br>**Confirm:** `v.seal(L)` returns a subject.

### Locks
```text
Unlocked: the transaction is not locked: previous_rev is the top only under lock=
LockTimeout: ledger …: write lock not had within 0.3s (database is locked)
```
**Cause:** a read that decides a write, in a transaction with no lock; or another process held the lock longer than your `lock=`, and nothing of yours was written. <br>**Fix:** `L.transaction(by=…, lock=30)`; keep slow work outside the block. <br>**Confirm:** `L.at().id` has moved.

### The values store refuses a save
The save raises whatever the store raised. **Cause:** a value's bytes are pushed before its rows are committed, and the push failed; no row was written. <br>**Fix:** [How to save a result whose ledger write failed](how-to-recover.md). <br>**Confirm:** `just history NAME` shows the name.

## Reading a ledger

### No value, or several
```text
KeyError: "'data/zz' has no value at rev 4"
KeyError: 'no sealed value matches at rev 4'
Multiple: kind=… matches 5: data/a, data/b, …
```
**Cause:** the name is wrong or was given at a later revision; `rev.value(...)` wants exactly one match. <br>**Fix:** read at the head, `L.at()`; add or remove a pred, or use `rev.values(...)`. <br>**Confirm:** `just history NAME`; `just values k=v …`

### An unknown predicate
```text
Unindexed: 'scor.e': no db/pred/scor.e declaration and no row carries it at rev 4 (a typo?)
```
**Fix:** correct it. <br>**Confirm:** `just history SUBJECT` lists a subject's predicates.

### The bytes are not here
```text
LedgerError: values …: cannot pull 4161bccd029b… (…)
FileNotFoundError: art store …: no bytes for …
```
**Cause:** the bytes are not cached on this machine. In the first, the values store is out of reach or lacks them, the reason in the brackets; in the second, the ledger names no values store, so they are only where they were sealed. <br>**Fix:** restore access to the store; or give the ledger one ([How to use a ledger](how-to-ledger.md), step 1), which receives what is sealed from then on. <br>**Confirm:** load the value again.

## Running a function through the ledger

### Uncommitted code, or code outside git
```text
NotEvaluated: …: the checkout of lab has uncommitted changes; a result would carry false provenance
NotEvaluated: …: its code (…) is outside any git checkout, so no commit can vouch for a result
```
**Cause:** an unsandboxed function's result is tied to a commit. <br>**Fix:** commit; `git init` first when there is no repository. To run while you edit, mount the function: a sandboxed run is tied to the bytes it loaded. <br>**Confirm:** `git status --short` is empty, and the run prints `ran`.

### The mount's repository has no checkout
```text
'mnt.readings.stats.mean' is under the mount 'readings' of repo 'lab', which has no checkout in this environment
```
**Cause:** a mount names a repository, and its checkout is found through the modules this process has imported; it imported none of them. <br>**Fix:** import a module of that repository first. For the shell, point the config's `run:` at a main of your own that does ([Command Line](cli.md)). <br>**Confirm:** `just mounts mnt` shows `<module>`, not `<cannot load: …>`.

### No return annotation
```text
TypeError: @dat.fn '…': a return annotation is required (-> a Value subclass, or any type to be wrapped in Value.Blob)
```
**Fix:** `-> float`, or a `Value` class. <br>**Confirm:** the module imports.

### A read the ledger cannot record
```text
UntracedRead: …/table.txt: an unsandboxed function reads a file of its repo outside the dats; …
UntracedRead: …: outside the mounts, the dats and the path folder
```
**Cause:** the function opened a file that would not be recorded as an input. <br>**Fix:** seal the file as a value and `rev.load` it; for a file of the function's own repository, mounting the function is enough. <br>**Confirm:** the run prints `ran`.

### A sandboxed function reaches outside
```text
ConfinedWrite: …: a sandboxed function writes only in its path folder
…: a sandboxed function does not use the network
ConfinedProcess: subprocess.Popen: a sandboxed function creates no process; one that needs a tool runs unsandboxed
```
A library may wrap the second in an error of its own, such as `URLError`. <br>**Fix:** declare `path: Path` and write there ([The function](api/ledger.md#the-function)); fetch before the run and pass the data as a value; name a function that needs a tool by its import name, not its `mnt.` name. <br>**Confirm:** the run prints `ran`.

### It ran again instead of hitting
`ran` where you expected `hit`: [How to find out why a call ran again](how-to-why-ran.md).

## Pinning and rerunning

### The pin was not pushed
```text
NotPinned: git push origin refs/tags/dat/… in … failed: …; the commit is not pinned
NotPinned: …: no remote; a pin pushes its tag, so the checkout needs one
```
**Cause:** the pin's tag could not be pushed; git's own words follow in the first. No row was written. <br>**Fix:** make `git push` work from that checkout and pin again. With no remote, add one, and delete the local tag the attempt left (`git tag -d dat/…`) before pinning again, or it passes for a pushed one. <br>**Confirm:** `git ls-remote --tags origin` lists `dat/…`.

### Nothing to pin
```text
NotPinned: …: rev 3 names no db/repo/g db/commit (the first clean run of code with a __version__ writes it); …
NotPinned: … is not a run's result (provenance seal): nothing to rerun
```
**Cause:** the function's package has no `__version__`, so its commit was not recorded; or the value was sealed by hand, and no function made it. <br>**Fix:** add `__version__` to the package's `__init__.py`, commit, run again. A hand-sealed input needs no pin. <br>**Confirm:** `just pin NAME` prints the tag.

## See also

- Concepts: [Core Concepts](concepts.md) 
- Command: [Command Line](cli.md) 
- API: the ledger's [exceptions](api/ledger.md#errors), each with what raises it
- Reference: [Glossary](glossary.md) 
