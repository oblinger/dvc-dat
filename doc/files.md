:>> [DAT](DAT.md) → [files](files.md) 
# Files map
For a contributor: what each file of the repository is for, and which page documents it.

## The repository

| Path | What it is |
| --- | --- |
| `dvc_dat/` | the package, mapped below |
| `bin/x` | `exec just run "$@"`: the short form of the command line |
| `justfile` | this repository's own recipes; it imports `dvc_dat/dvc_dat.just` |
| `tests/` | the suite ([Testing](testing.md)) |
| `doc/` | the site's pages |
| `doc/api/` | the reference pages and the two module pages |
| `doc/DAT Demos/` | the tutorials: edit the `.py`, never the `.ipynb`, and run `just demo` |
| `doc/sync_cli_usage.py` | writes the usage block of [Command Line](cli.md) from the recipes |
| `mkdocs.yml` | the site: its navigation and plugins; a new page is added here |
| `scripts/check_public.py` | refuses a tracked file that names something private |
| `CHANGELOG.md` | what each release changed; a user-visible change adds a line |
| `pyproject.toml`, `uv.lock` | the extras, the development groups, the locked versions |

`site/`, `.cache/` and `.venv/` are built and ignored.

## The package: dats and names

| Module | What it holds |
| --- | --- |
| `core.py` | `Dat`, `DatManager`, `DatContainer`, configuration ([page](api/core.md)) |
| `namespace.py`, `do.py` | `Namespace`; the default one, and the command line ([page](api/do.md)) |
| `expand.py` | the `${…}` grammar ([page](expand.md)) |
| `just.py` | `@dat.command` and the generated recipes ([page](api/just.md)) |
| `dvc_dat.just` | the recipes a project imports: `run`, `mounts`, the ledger verbs ([page](cli.md)) |
| `dat_tools.py` | listing dats and reporting over them, mounted as `dt` ([page](api/dat_tools.md)) |
| `dat.py` | the decorators under one name: `@dat.fn`, `@dat.command` ([page](api/ledger.md#dvc_datdat-interface)) |
| `datrun.py` | what a sandboxed run does when it makes a dat |
| `__main__.py` | `python -m dvc_dat`, what `just run` starts by default |
| `docs/vault.py` | the MkDocs plugin `dat-vault` ([page](api/index.md#the-pages)) |

## The package: the ledger
All of `dvc_dat/ledger/`, documented on [DAT Ledger](api/ledger.md); the right column names the section.

| Module | What it holds, and the section |
| --- | --- |
| `ledger.py`, `rev.py`, `txn.py` | `Ledger`, `Rev` with `Ref` and `Row`, `Transaction`: [Revisions and transactions](api/ledger.md#revisions-and-transactions) |
| `fold.py`, `codec.py` | what a subject holds as of a revision; objects to stored text and back: [The fold](api/ledger.md#the-fold) |
| `store.py`, `pgstore.py` | the SQLite and Postgres stores, and the art store of bytes: [Storage](api/ledger.md#storage) |
| `spill.py` | rows too large for the table: [Large values](api/ledger.md#large-values) |
| `backends.py` | stores registered by URI scheme: [Backends](api/ledger.md#backends) |
| `named.py` | `ledgers`, `L` and the guards: [Many ledgers](api/ledger.md#many-ledgers) |
| `value.py`, `video.py`, `code.py` | `Value` and its shipped classes: [Value](api/ledger.md#value-interface), [Video](api/ledger.md#video-interface) |
| `fn.py`, `rundat.py` | a function called through the ledger, and a dat's run: [Running](api/ledger.md#running) |
| `sandbox.py`, `worker.py` | the confined process a mounted function runs in: [The execution environment](api/ledger.md#the-execution-environment) |
| `env.py` | the checkouts and the platform a run records: [The execution environment](api/ledger.md#the-execution-environment) |
| `trace.py` | what a run read, and whether it still holds: [Value Provenance](api/ledger.md#value-provenance) |
| `policy.py`, `warm.py` | memo policies; the in-process memo `@dat.warm`: [Memoization](api/ledger.md#memoization-and-the-platform) |
| `pin.py`, `claim.py` | pin and rerun; the `reproducible=` claim: [Rerunnability](api/ledger.md#rerunnability) |
| `copying.py` | `copy` between ledgers: [Copying](api/ledger.md#copying) |
| `kept.py` | values sealed here and not saved: [How to save a result](how-to-recover.md) |
| `namespace.py` | names resolved through a ledger's mounts: [The namespace over a ledger](api/ledger.md#the-namespace-over-a-ledger) |
| `helpers.py` | `bump`, `bump_source`: [Versioning](api/ledger.md#versioning) |
| `recipes.py` | the ledger verbs of `just`: [Command Line](cli.md#the-ledger-verbs) |
| `errors.py` | the exceptions: [Errors](api/ledger.md#errors) |
| `hooks.py` | how the dat half registers itself, so the ledger imports none of it |

## See also

- Design: [Architecture](DAT%20Architecture.md), how the two halves connect
- API: [API Reference](api/index.md) 
- Tests: [Testing](testing.md) 
