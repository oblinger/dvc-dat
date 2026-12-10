:>> [DAT](DAT.md) → [install](install.md) 
# Install, run and test
Installing dvc_dat and its extras, running it from a shell, running its test suite, and the demo notebooks' sources.

## Installation

From GitHub (the package is not on PyPI yet):

```bash
pip install "git+https://github.com/oblinger/dvc-dat"
```

A release by its tag: `pip install "dvc_dat @ git+https://github.com/oblinger/dvc-dat@v3.2.0"`.
From a clone: `pip install -e .`. The base install needs pyyaml alone; it stores a spec as given and expands
`${unique:}`, and nothing else.

| Extra | Adds |
| --- | --- |
| `expand` | omegaconf: the whole `${…}` grammar in a spec (`${batch}`, `${ns:a.b}`, `${now:%Y}`; [The {} grammar](expand.md)) |
| `hydra` | hydra-core (brings `expand`): Hydra's override grammar on the command line (`+k=v`, `~k`, `a,b`, `-m`) |
| `tools` | pandas: the tables (`dt.from_dat`, `Cube`) |
| `excel` | xlsxwriter (brings `tools`): Excel reports |
| `pg` | psycopg: a ledger in a Postgres database |
| `video` | fsspec: a `Video` value read from a URL (`gs://` also needs gcsfs, `https://` aiohttp) |

`pip install -e ".[hydra]"` is the full spec grammar; `pip install -e ".[hydra,tools,excel,pg,video]"` is every extra.

## Usage

```bash
# Dat.manager.run("catalog.experiment", epochs=200)
just run catalog.experiment epochs=200
# the same: bin/x is `exec just run "$@"`
x catalog.experiment epochs=200
# print the Dat.manager.run(...) call instead of making it,
# then the resolved spec
x catalog.experiment epochs=200 --dry-run
just mounts catalog
x --info
```

`just run` is the one way to run: the `run` recipe of `dvc_dat.just`, which a project's justfile imports. It
configures itself from the nearest `.datconfig.yaml` and runs your project's `run:` main from any directory with no
environment activated. See [the CLI reference](cli.md).

## Testing

```bash
uv run python -m pytest
```

The Postgres cases (the `pg` half of the ledger suite, `tests/load/test_inproc.py`, the load floor) run only when
`DVC_DAT_TEST_PG` names a server; unset, they skip and say how to enable them. There is no default address. They
create and drop databases and schemas on that server, so give them a disposable one:

```bash
docker run -d -p 5432:5432 \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16
export DVC_DAT_TEST_PG=postgresql://postgres@localhost:5432/postgres
uv run python -m pytest
```

Set and unreachable, they fail rather than skip. An address on port 5433 (in the URL, a `port=` parameter, or
`PGPORT` for a host that names none) stops the run before collection: on the development laptop 5433 is the Cloud
SQL proxy to the production ledger. `DVC_DAT_TEST_PG_ALLOW_5433=1` lifts that for a disposable server that really is
on 5433. CI's `postgres` job sets the variable to its Postgres 16 service. The rule lives in `tests/pg_server.py`.

## Demos

Runnable notebooks in [`doc/DAT Demos/`](https://github.com/oblinger/dvc-dat/tree/main/doc/DAT%20Demos), each paired
with a `py:percent` script (jupytext) and executed with its outputs kept; `just demo` regenerates and re-runs them.
Edit the `.py`, never the `.ipynb`. The reading order is on [Tutorials](tutorials.md).

- [`demo-walkthrough`](DAT%20Demos/demo-walkthrough.ipynb) — a small project end to end: a mounted folder of YAML
  templates, a `dat.base` chain, `Dat.manager.run()` and a keyword fork, loading a dat, the `merge_dicts` recipe,
  and the command-line main.
- [`demo-dats`](DAT%20Demos/demo-dats.ipynb) — dats, dependencies and versions: seal, hash, `dat.dependencies` two
  deep.
- [`demo-etl`](DAT%20Demos/demo-etl.ipynb) — an ETL chain over a game set (a binning per game, a cumulative binning
  built recursively, a podium) and what each change recomputes.
- The ledger's four notebooks, `doc/DAT Demos/ledger-*.py` (run by `tests/ledger/test_notebooks.py`):
  [`ledger-triples`](DAT%20Demos/ledger-triples.ipynb), [`ledger-values`](DAT%20Demos/ledger-values.ipynb),
  [`ledger-dats`](DAT%20Demos/ledger-dats.ipynb), [`ledger-just`](DAT%20Demos/ledger-just.ipynb).
  See [The ledger](api/ledger.md).
