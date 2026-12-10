:>> [DAT](DAT.md) → [about](about.md) 
# About
Who built dvc_dat, its licence and version, and the versioning rule for its public contract.

dvc-dat is a ledger for Python work: each result is stored with the exact code and inputs that produced it.

- **Licence** — MIT ([LICENSE](https://github.com/oblinger/dvc-dat/blob/main/LICENSE)).
- **Version** — 3.2.0 (2026-11-16), the third major; tested on every push, versioned by semver; installed from
  GitHub, not yet on PyPI.

Developed by [Dan Oblinger](https://oblinger.github.io/).

## Version numbers

Releases follow [semver](https://semver.org), as `CHANGELOG.md` states it:
a major marks a different DAT and is cut only by the owner (1.x the
original DAT, 2.x DAT with the ledger, 3.x DAT with the `${…}` grammar); a minor is a notable capability,
one per run of related changes; everything else is a patch. Every release is listed in `CHANGELOG.md` at the repo root.
Consumers pin a tag: `dvc_dat @ git+https://github.com/oblinger/dvc-dat@v3.2.0`.
