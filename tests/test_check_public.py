"""`scripts/check_public.py`: each kind of private reference it refuses, and the lines it lets through."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_public.py"
spec = importlib.util.spec_from_file_location("check_public", SCRIPT)
check_public = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_public)


def kinds(tmp_path, line: str, name: str = "page.md") -> set:
    path = tmp_path / name
    path.write_text(line + "\n")
    return {kind for _, kind, _ in check_public.hits(str(path))}


# Each sample is assembled from parts, so this file holds none of the shapes it tests.
@pytest.mark.parametrize("line, kind", [
    ("see [x](" + "ha" + "://pop/doc)", "vault link"),
    ("[" + "[Some Page]]", "wiki link"),
    ("/Use" + "rs/someone/notes", "private path"),
    ("as " + "Ju" + "an said", "person"),
    ("dat.base=cfg.run." + "t" + "455-b1", "tracking id"),
    ("branch `" + "r" + "0017-pg-load`", "tracking id"),
    ("branch `" + "row" + "-1468`", "tracking id"),
    ("/tmp/" + "svp" + "1468/res", "tracking id"),
    ("remote_prefix: " + "sv-ai" + "-data/", "internal resource"),
    ("Measured on `" + "dev_" + "job26`", "internal resource"),
    ("built by " + "sports" + "visio", "organization"),
])
def test_a_private_reference_is_found(tmp_path, line, kind):
    assert kind in kinds(tmp_path, line)


@pytest.mark.parametrize("line", [
    "import clips  # noqa: E402,F401",
    'L.at().run("mnt.exp.train.fit", lr=1e-3)',
    "t.add(\"game/G1\", \"court\", \"north\")",
    "a sha256 such as 9f3c0a1b2d and a GPU such as an H100",
])
def test_an_ordinary_line_passes(tmp_path, line):
    assert kinds(tmp_path, line) == set()


def test_the_author_is_allowed_only_where_listed(tmp_path):
    author = "D" + "an Oblinger"
    assert kinds(tmp_path, f'authors = [{{name = "{author}"}}]', "other.toml") == {"person"}
    assert check_public.ALLOW_TEXT["pyproject.toml"] == (author,)
