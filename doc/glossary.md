:>> [DAT](DAT.md) → [glossary](glossary.md) 
# Glossary
The words these pages use in a sense of their own, each in a sentence or two, with the page that explains it.

## Dats

| Word | Meaning | Explained in |
| --- | --- | --- |
| **dat** | A folder that holds its own complete recipe, `_spec_.yaml`, beside what running it produced. | [Core Concepts](concepts.md) |
| **spec** | The recipe: a YAML mapping whose `dat:` section says which function to run, with what, and where the folder goes. Written once, never edited. | [Spec Format](spec-format.md) |
| **result** | `_result_.yaml`: the run's scalar results, and the dat's hash, standing and dependencies. | [Spec Format](spec-format.md) |
| **run** | `run/` inside a dat: when, where and by which commit it was made, and its scratch folder. Outside the dat's hash. | [The run sub-dat](api/core.md#the-run-sub-dat) |
| **seal** | To fix a dat's or a value's content for good, under a hash. | [Sealing](api/core.md#sealing-and-the-content-hash) |
| **standing** | How far a dat can be relied on: `rolling`, `open`, `sealed`, `referenceable`. | [Standing](api/core.md#standing) |
| **referenceable** | The highest standing: sealed, made by committed code from inputs that are all referenceable. | [How to](how-to-referenceable.md) |
| **dependency** | An input a run loaded, recorded with its hash as it was loaded. | [Dependency capture](api/core.md#dependency-capture) |
| **artifact** | A file or folder stored under its hash with no recipe, such as a downloaded model. | [Artifacts](api/core.md#artifacts-and-the-index) |
| **template** | A spec kept under a name to be run many times; each run writes a spec of its own. | [Core Concepts](concepts.md) |
| **fork** | The spec a run writes when keywords are laid over a template's. | [Core Concepts](concepts.md) |
| **manager** | The object that creates, finds and runs the dats of a project's folders: `Dat.manager`. | [The manager](api/core.md#the-manager-is-the-world) |

## Names

| Word | Meaning | Explained in |
| --- | --- | --- |
| **namespace** | What turns a dotted name into an object: mounted names first, then imports. `Dat.ns`, `rev.ns`. | [Namespace](api/do.md) |
| **mount** | A name given to a folder, file, module or value that Python would not import. On a ledger, a name `mnt.<prefix>` for a folder of a git repository. | [Mounts](mount-commands.md) |
| **target** | What `just run` runs: the name of a spec or a function, or a spec file. | [Command Line](cli.md#arguments) |
| **reference** | `${…}` in a spec's text, filled when the dat is created. | [The ${…} grammar](expand.md) |

## The ledger

| Word | Meaning | Explained in |
| --- | --- | --- |
| **ledger** | A project's history as rows that are only ever added. | [DAT Ledger](api/ledger.md) |
| **row** | One fact: a subject, a predicate and an object, written at a revision. | [Row](api/ledger.md#row-interface) |
| **predicate**, **pred** | The middle of a row: what is being said of the subject. A value's preds are the facts it can be found by. | [The db/ vocabulary](api/ledger.md) |
| **revision** | The ledger as one transaction left it, numbered from 1. `L.at(n)` reads it, unchanged by anything later. | [Revisions](api/ledger.md#revisions-and-transactions) |
| **head** | The newest revision: `L.at()`. | [Revisions](api/ledger.md#revisions-and-transactions) |
| **transaction** | A block whose writes become one revision together, or none. | [Revisions](api/ledger.md#revisions-and-transactions) |
| **value** | An object on the ledger, stored as bytes under their hash, with what it was made from. A dat is one. | [Value](api/ledger.md#value-interface) |
| **subject** | What a row is about. A value's own is a hash of its bytes, preds and dependencies. | [The db/ vocabulary](api/ledger.md) |
| **alias** | A name for a value. It can be moved to another value; its history stays. | [How to use a ledger](how-to-ledger.md) |
| **art store** | A machine's cache of values' bytes, by hash. | [Storage](api/ledger.md#storage) |
| **values store** | Where a ledger's bytes live beyond one machine, named by its `db/values` row. | [Backends](api/ledger.md#backends) |
| **root ledger** | The one that lists a project's other ledgers by name, its registry. | [Many ledgers](api/ledger.md#many-ledgers) |
| **active ledger** | The one work lands on when no ledger is named: `L`. | [Many ledgers](api/ledger.md#many-ledgers) |

## Running through the ledger

| Word | Meaning | Explained in |
| --- | --- | --- |
| **ledger function** | A Python function marked `@dat.fn`, taking the revision first; its result is sealed as a value. | [The function](api/ledger.md#the-function) |
| **hit**, **miss** | A call answered by a stored result whose recorded inputs all still hold; one that had to run. | [Memoization](api/ledger.md#memoization-and-the-platform) |
| **provenance** | What a value was made from: its function, commit, platform and everything it read. | [Value Provenance](api/ledger.md#value-provenance) |
| **memo policy** | The rule for how much of the recorded machine must agree for a hit. | [Memoization](api/ledger.md#memoization-and-the-platform) |
| **sandboxed** | Run in a fresh process that sees only the mounted code, and is tied to the bytes it loaded. A function named by import is unsandboxed, and tied to a commit. | [The execution environment](api/ledger.md#the-execution-environment) |
| **draft** | A result computed and not stored: `seal=False`. | [Running](api/ledger.md#running) |
| **pin** | A pushed git tag that keeps the commit behind a value from being lost. | [Rerunnability](api/ledger.md#rerunnability) |
| **rerun** | A pinned value's function run again at its own commit, the two hashes compared. | [Rerunnability](api/ledger.md#rerunnability) |
| **reproducible** | A function's claim of how closely a rerun will match: `"exact"`, `True`, `None`, `False`. | [Reproducibility](api/ledger.md#reproducibility) |
| **reduce** | To fold a function over a set of inputs, starting from results of its subsets already stored. | [Reduce](api/ledger.md#reduce) |

## See also

- Concepts: [Core Concepts](concepts.md) 
- Guide: [A first result](guide.md), most of the ledger's words in use
- API: [API Reference](api/index.md) 
