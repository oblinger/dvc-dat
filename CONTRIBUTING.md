# Contributing

Issues and pull requests are welcome at https://github.com/oblinger/dvc-dat.

## Set up and test

```bash
git clone https://github.com/oblinger/dvc-dat && cd dvc-dat
uv sync                          # the dev environment from uv.lock
uv run python -m pytest -n 2 --dist loadgroup   # the suite; Postgres cases skip unless DVC_DAT_TEST_PG is set
just docs check                  # the documentation site, built strict
```

[Install, run and test](https://oblinger.github.io/dvc-dat/install/) covers the extras, the Postgres cases and the
demo notebooks. A notebook's source is its `.py` in `doc/DAT Demos/`; `just demo` regenerates and runs the `.ipynb`.

## Pull requests

- One change per pull request, with its tests.
- The title is a Conventional Commit (`fix(ledger): …`, `docs: …`); the squash-merge subject is the title.
- A user-visible change adds a line under `## Unreleased` in `CHANGELOG.md`.
- CI runs the suite (Python 3.11 and 3.14, and once against Postgres) on a pull request that touches code, and
  `scripts/check_public.py` on every one; the site is built and deployed from `main`.
