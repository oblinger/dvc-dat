"""Code no commit holds never reads clean: the file defining the function that ran, and on a ledger the modules
its ``code`` records, must be tracked. An untracked file that is not that code leaves the checkout clean."""

import importlib.util
import re

import pytest

from dvc_dat.core import DatManager, _code_of
from dvc_dat.ledger import NotClean, NotEvaluated, set_env_provider
from test_code import FN, forget, git, mounted  # noqa: F401  (a fixture)

DAT_FN = "def make(dat):\n    dat.get_results()['n'] = 1\n    dat.save()\n"


@pytest.fixture
def repo(tmp_path, monkeypatch, L):
    """A checkout holding the package ``untr``, tracked and versioned, discovered for real."""
    root = tmp_path / "untr-repo"
    (root / "untr").mkdir(parents=True)
    (root / "untr/__init__.py").write_text('__version__ = "1.0.0"\n')
    (root / "untr/kept.py").write_text(FN)
    (root / "untr/keptdat.py").write_text(DAT_FN)
    (root / ".gitattributes").write_text("doc/** dat-noncode\n")
    (root / ".gitignore").write_text("ignored*.py\n.venv/\n__pycache__/\n")
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "one")
    monkeypatch.syspath_prepend(str(root))
    forget("untr")
    old = set_env_provider(None)
    yield root
    set_env_provider(old)
    forget("untr")


def commit(repo):
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "more")


# -- a plain dat ----------------------------------------------------------------------------------------------

def loaded(path):
    """The function ``make`` of the file at ``path``."""
    spec = importlib.util.spec_from_file_location("untr_loaded", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.make


@pytest.mark.parametrize("rel, dirty", [
    ("untr/keptdat.py", False),
    ("untr/new.py", True),
    ("untr/new[1].py", True),                               # a glob character in a name is only a character
    ("untr/ignored.py", True),                              # git does not mention it; no commit holds it either
    ("doc/page.py", False),                                 # marked not code
    (".venv/lib/site-packages/dep.py", False),              # an installed package: the environment's, not the repo's
])
def test_the_file_defining_the_function_must_be_tracked(repo, rel, dirty):
    path = repo / rel
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DAT_FN)
    (repo / "notes.txt").write_text("a stray note")
    (repo / "untr/scratch.py").write_text("X = 1\n")        # nor does an untracked module that did not run
    code = _code_of(loaded(path))
    assert code["dirty"] is dirty and code["commit"] == git(repo, "rev-parse", "HEAD")


def test_a_dat_made_by_untracked_code_is_not_referenceable(repo, tmp_path):
    (repo / "untr/new.py").write_text(DAT_FN)
    m = DatManager(dat_folders=[str(tmp_path / "data")])
    m.run({"dat": {"do": "untr.keptdat.make", "name": "kept"}})
    m.run({"dat": {"do": "untr.new.make", "name": "new"}})
    assert (m.standing("kept"), m.standing("new")) == ("referenceable", "sealed")
    with pytest.raises(Exception) as e:
        m.run({"dat": {"do": "untr.new.make", "name": "demand", "standing": "referenceable"}})
    assert isinstance(e.value.__cause__, RuntimeError) and "is dirty" in str(e.value.__cause__)
    commit(repo)
    m.run({"dat": {"do": "untr.new.make", "name": "demand2", "standing": "referenceable"}})
    assert m.standing("demand2") == "referenceable"


# -- a ledger -------------------------------------------------------------------------------------------------

def test_an_untracked_function_does_not_run_on_a_ledger_until_committed(L, repo):
    (repo / "untr/new.py").write_text(FN)
    top = L.at().id
    f = L.at().ns.load("untr.new.length")
    assert re.fullmatch(r"[0-9a-f]{8}\+dirty", f.code.version)
    with pytest.raises(NotEvaluated, match=r"untr/new\.py"):
        f(a=(0, 0), b=(3, 4))
    with pytest.raises(NotClean, match=r"untr/new\.py"):
        f(a=(0, 0), b=(3, 4), clean=True)
    draft = f(a=(0, 0), b=(3, 4), seal=False)               # a draft simply runs, and stays one
    commit(repo)
    with pytest.raises(NotEvaluated, match="uncommitted"):
        draft.seal(L)
    assert L.at().id == top
    assert L.at().run("untr.new.length", a=(0, 0), b=(3, 4)).obj == 2.5
    assert L.at()["db/repo/untr-repo", "db/commit"] == git(repo, "rev-parse", "HEAD")


def test_an_untracked_module_the_function_imports_counts(L, repo):
    (repo / "untr/helper.py").write_text("X = 1\n")
    assert L.at().run("untr.kept.length", a=(0, 0), b=(3, 4)).obj == 2.5      # untracked, not imported: clean
    (repo / "untr/kept.py").write_text("from untr import helper  # noqa: F401\n" + FN)
    git(repo, "commit", "-q", "-am", "imports a helper left out of the commit")
    forget("untr")
    with pytest.raises(NotEvaluated, match=r"untr/helper\.py"):
        L.at().run("untr.kept.length", a=(0, 0), b=(6, 8))


def test_mounted_untracked_code_takes_no_declared_version_and_moves_no_clock(mounted):  # noqa: F811
    L, repo = mounted
    (repo / "plane/new.py").write_text(FN)
    assert L.at().ns.load("mnt.plane.measure.length").code.version == "2.7.1"
    f = L.at().ns.load("mnt.plane.new.length")
    assert re.fullmatch(r"[0-9a-f]{8}\+dirty", f.code.version)
    assert f(a=(0, 0), b=(3, 4)).obj == 2.5                 # a sandboxed miss runs, its bytes recorded
    assert L.at().get("db/repo/code-repo", "db/commit") is None


def test_an_untracked_module_a_mounted_body_imports_as_it_runs_moves_no_clock(mounted):  # noqa: F811
    L, repo = mounted
    (repo / "plane/late.py").write_text("X = 1\n")
    (repo / "plane/measure.py").write_text(FN.replace(
        "    return", "    import importlib\n    importlib.import_module('plane.' + 'late')\n    return"))
    git(repo, "commit", "-q", "-am", "a dynamic import")
    L.at().run("mnt.plane.measure.length", a=(0, 0), b=(3, 4))
    assert L.at().get("db/repo/code-repo", "db/commit") is None
    commit(repo)
    L.at().run("mnt.plane.measure.length", a=(0, 0), b=(6, 8))
    assert L.at()["db/repo/code-repo", "db/commit"] == git(repo, "rev-parse", "HEAD")
