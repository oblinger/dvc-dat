# How-to
You have a task and know the library. Each row is one task, its page or section the preconditions, the commands and what they print.

| Task | Where |
| --- | --- |
| Go from nothing to a first result | [Guide](guide.md) |
| Set up a project: `.datconfig.yaml` | [Configuration](concepts.md#configuration-datconfigyaml) |
| Run a spec and fork it | [Arguments fork a spec](concepts.md#arguments-fork-a-spec-they-never-ride-beside-it) · [Arguments](cli.md#arguments) |
| Run from a shell | [`just run`](cli.md) · [`dvc_dat.just` in every project](cli.md#dvc_datjust-run-and-mounts-in-every-project) |
| Declare a command | [`@dat.command`](cli.md#commands-datcommand-and-dattargetsjust) |
| Mount a folder or a module | [Mounts](mount-commands.md) |
| Use a ledger: create it, seal values and a dat, push and pull, read a revision, choose a memo policy | [How to use a ledger](how-to-ledger.md) |
| Put a value on the ledger, find it by preds; read as of a revision | [The ledger verbs](cli.md#the-ledger-verbs) · the [ledger: values](DAT%20Demos/ledger-values.ipynb) notebook |
| Find out why a dat is not referenceable | [How to](how-to-referenceable.md) |
| Find out why a call ran again | [How to](how-to-why-ran.md) |
| Save a result whose ledger write failed | [How to](how-to-recover.md) |
| Copy a result to another ledger | [How to](how-to-copy.md) |
| Get past an error message | [Troubleshooting](troubleshooting.md) |
| Write a `${…}` reference in a spec | [The ${…} grammar](expand.md) |
| Look up a key of `_spec_.yaml` or `_result_.yaml` | [Spec format](spec-format.md) |

No task here: [Tutorials](tutorials.md) teach the library, [API Reference](api/index.md) names every call, the [Glossary](glossary.md) every word. Working on the library itself: [Files map](files.md), [Testing](testing.md).
