"""Reading a mounted root's ``__version__`` never makes the process that runs a body load a package twice."""

import subprocess
import sys
import textwrap

import backends
import pytest

from dvc_dat.ledger import set_env_provider
from dvc_dat.ledger.sandbox import shutdown

pytest.importorskip("numpy")

REPO = {
    "pyproject.toml": '[project]\nname = "probe-repo"\nversion = "0.1.0"\n',
    "probe_anchor.py": "",                  # imported so discovery sees the checkout
    "arrays/__init__.py": 'import numpy as np\nfrom . import part\n__version__ = "1.4.2"\n',
    "arrays/part.py": "",
    "arrays/calc.py": textwrap.dedent('''
        import numpy as np
        from dvc_dat import dat

        @dat.fn
        def low(rev, *, n: int) -> dict:
            return {"min": int(np.arange(3, 3 + n).min())}
    '''),
    "quiet/__init__.py": 'from . import part\n__version__ = "0.3.0"\n',
    "quiet/part.py": "",
    "quiet/calc.py": textwrap.dedent('''
        from dvc_dat import dat

        @dat.fn
        def twice(rev, *, n: int) -> dict:
            return {"n": 2 * n}
    '''),
    "caller/__init__.py": "",
    "caller/calls.py": textwrap.dedent('''
        from dvc_dat import dat

        @dat.fn
        def after(rev, *, n: int) -> dict:
            inner = rev.run("mnt.arrays.calc.low", n=n).obj["min"]
            import numpy as np
            return {"inner": inner, "min": int(np.arange(5, 5 + n).min())}

        @dat.fn
        def only(rev, *, n: int) -> dict:
            return {"inner": rev.run("mnt.quiet.calc.twice", n=n).obj["n"]}
    '''),
}


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                   capture_output=True)


@pytest.fixture
def probed(tmp_path, monkeypatch):
    repo = tmp_path / "probe-repo"
    for rel, text in REPO.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "one")
    monkeypatch.syspath_prepend(str(repo))
    sys.modules.pop("probe_anchor", None)
    import probe_anchor  # noqa: F401  (discovery sees the checkout)
    old = set_env_provider(None)
    L = backends.make("sqlite", tmp_path / "ledger")
    with L.transaction(by="t") as t:
        for prefix in ("arrays", "quiet", "caller"):
            t.add(f"db/mount/{prefix}", "db/root", prefix)
            t.add(f"db/mount/{prefix}", "db/repo", "probe-repo")
    yield L
    shutdown()
    set_env_provider(old)
    sys.modules.pop("probe_anchor", None)


def _modules(L, v):
    return L.at()[v.dependencies["code"], "db/modules"]


def test_a_root_that_imports_numpy_runs_a_body_that_uses_it(probed):
    L = probed
    fn = L.at().ns.load("mnt.arrays.calc.low")          # the parent's read, in a child of the server
    assert fn.code.version == "1.4.2" and "arrays" not in sys.modules
    v = L.at().run("mnt.arrays.calc.low", n=4)          # the child's own read, before the body
    assert v.obj == {"min": 3}
    mods = _modules(L, v)
    assert [k for k in mods if k.startswith("arrays/")] == ["arrays/__init__.py", "arrays/calc.py", "arrays/part.py"]
    assert "dist:numpy" in mods                         # what the run loaded is still counted as its own
    assert v.matches(L.at())


def test_a_nested_run_under_a_root_that_imports_numpy_leaves_the_callers_numpy_whole(probed):
    L = probed
    v = L.at().run("mnt.caller.calls.after", n=4)       # the root's version is read inside the caller's body
    assert v.obj == {"inner": 3, "min": 5}
    assert "dist:numpy" in _modules(L, v)


def test_reading_a_nested_functions_version_credits_the_caller_with_nothing(probed):
    L = probed
    v = L.at().run("mnt.caller.calls.only", n=4)
    assert v.obj == {"inner": 8}
    assert sorted(_modules(L, v)) == ["caller/__init__.py", "caller/calls.py"]
