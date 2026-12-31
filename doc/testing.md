:>> [DAT](DAT.md) → [testing](testing.md) 
# Testing
For a contributor: which checks there are, what each one guards, how to run it and what a pass looks like.

Everything runs from a clone after `uv sync`; `just docs check` syncs its own group. The commands to run before a pull request are in [CONTRIBUTING](https://github.com/oblinger/dvc-dat/blob/main/CONTRIBUTING.md).

## The checks

| Check | What it guards, how to run it, what passes |
| --- | --- |
| **The suite** | **Guards:** the whole library, on SQLite. <br>**Run:** `uv run python -m pytest -n 2 --dist loadgroup` <br>**Pass:** no `failed` in the last line; about seven minutes on a laptop with two workers. Some 600 skips are normal: the Postgres half and the site tests. |
| **One file** | **Run:** `uv run python -m pytest -q tests/ledger/test_pin.py` <br>**Pass:** `12 passed, 12 skipped`; each test appears twice, once per store. |
| **Postgres** | **Guards:** the same ledger tests on a Postgres store. <br>**Run:** set `DVC_DAT_TEST_PG` to a disposable server, then the suite ([Install, run and test](install.md#testing)). <br>**Pass:** the Postgres cases run instead of skipping. |
| **Install tiers** | **Guards:** the base install and `[expand]` work without the other extras. <br>**Run:** `just test-tiers`, which runs the suite three times and changes what `.venv` holds. <br>**Pass:** three clean runs. |
| **Notebooks** | **Guards:** every tutorial runs top to bottom, and each `.ipynb` matches its `.py`. <br>**Run:** part of the suite: `tests/test_demo_notebooks.py`, `tests/test_examples.py`, `tests/ledger/test_notebooks.py`. |
| **Load harness** | **Guards:** a ledger's invariants with many processes writing. <br>**Run:** `uv run python -m pytest -m load tests/load`; skipped otherwise. What it measured is in its [README](https://github.com/oblinger/dvc-dat/blob/main/tests/load/README.md). |
| **The site** | **Guards:** every link and reference in the docs, and the usage block of [Command Line](cli.md). <br>**Run:** `just docs check` <br>**Pass:** the strict build ends in `Documentation built`, and no site test fails. |
| **Public references** | **Guards:** no tracked file names a private path, person or tracking id. <br>**Run:** `python scripts/check_public.py` <br>**Pass:** exit 0. It reads tracked files, so `git add` a new one first. |

## Which tests cover what

| Tests | Cover |
| --- | --- |
| `tests/test_*.py` | dats, the manager, configuration, specs, the command line, the docs site |
| `tests/ledger/` | the ledger: transactions, values, memoization, the sandbox, pins, copies |
| `tests/ledger/model.py` | a plain-list model of the ledger that random histories are checked against |
| `tests/load/` | many processes and threads on one ledger |

A test for a ledger behaviour takes the suite's ledger fixture (`tests/ledger/conftest.py`) and so runs on both stores with nothing more to write.

## What runs in CI
On a pull request that touches code, and on every push to `main`:

| Job | Runs |
| --- | --- |
| `pytest` | the suite: every extra on Python 3.11 and 3.14, then base and `[expand]` on 3.11 |
| `sequential` | the suite in one process, so a test that leaves state behind breaks the next one |
| `postgres` | the suite against Postgres 16 |
| `public` | `scripts/check_public.py`, on every pull request, docs included |

The site is built, tested and deployed from `main` only, so run `just docs check` yourself on a change to the docs.

## When a failure is not the code

- **`…a_kept_part_is_a_clone…` fails alone.** It measures the disk's free space around a 1 GiB copy, and another program wrote to the disk meanwhile. Run its file again by itself.
- **The site tests skip.** They need the docs group and a built `site/`: `just docs check` does both.
- **The run stops before collecting, naming port 5433.** `DVC_DAT_TEST_PG` points at the one port the suite refuses ([why](install.md#testing)).

## See also

- Reference: [Files map](files.md) 
- Task: [Install, run and test](install.md) 
- Design: [Architecture](DAT%20Architecture.md) 
