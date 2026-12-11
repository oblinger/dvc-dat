"""A cube over containers names each point's container in one `container` column."""
import pytest

from dvc_dat import Dat

pytest.importorskip("pandas")
from dvc_dat.dat_tools import Cube  # noqa: E402

KIND = "dvc_dat.core.DatContainer"


@pytest.fixture
def world(tmp_path):
    from dvc_dat import DatManager, Namespace

    saved = Dat.manager
    data = tmp_path / "data"
    data.mkdir()
    m = DatManager(dat_folders=[str(data)], art_folder=str(tmp_path / "art"), ns=Namespace())
    Dat.manager = m
    yield m
    Dat.manager = saved


def _hello(world):
    """Two sibling containers whose children share names: hello5/0, hello5/1, hello10/0."""
    for c in ("hello5", "hello10"):
        world.create({"dat": {"name": c, "kind": KIND}})
    for name in ("hello5/0", "hello5/1", "hello10/0"):
        world.create({"dat": {"name": name}})
    return [world.load("hello5"), world.load("hello10")]


def _rows(cube):
    return sorted(tuple(sorted(p.items())) for p in cube.points)


def test_sibling_containers_points_are_told_apart(world):
    cube = Cube(dats=_hello(world), point_fns=[lambda d: {"x": 1}])
    assert _rows(cube) == sorted([
        (("container", "hello5"), ("list", "0"), ("x", 1)),
        (("container", "hello5"), ("list", "1"), ("x", 1)),
        (("container", "hello10"), ("list", "0"), ("x", 1)),
    ])
    assert list(cube.get_df().columns) == ["container", "list", "x"]


def test_one_container_by_name(world):
    _hello(world)
    cube = Cube(dats="hello10", point_fns=[lambda d: {"x": 1}])
    assert cube.points == [{"container": "hello10", "list": "0", "x": 1}]


def test_nested_container_names_the_nearest_container(world):
    a = world.create({"dat": {"name": "A", "kind": KIND}})
    world.create({"dat": {"name": "A/B", "kind": KIND}})
    world.create({"dat": {"name": "A/B/C"}})
    world.create({"dat": {"name": "A/D"}})
    cube = Cube(dats=a, point_fns=[lambda d: {"leaf": d.get_path_name()}])
    assert sorted((p["container"], p["list"], p["leaf"]) for p in cube.points) == [
        ("A", "D", "A/D"), ("A/B", "C", "A/B/C")]


def test_a_point_fns_own_container_key_is_kept(world):
    cube = Cube(dats=_hello(world)[:1], point_fns=[lambda d: {"container": "mine"}])
    assert sorted((p["container3"], p["list"], p["container"]) for p in cube.points) == [
        ("hello5", "0", "mine"), ("hello5", "1", "mine")]


def test_plain_dats_get_no_container_column(world):
    d1 = world.create({"dat": {"name": "p/one"}})
    d2 = world.create({"dat": {"name": "q/two"}})
    assert Cube(dats=[d1, d2], point_fns=[lambda d: {"x": 1}]).points == [
        {"list": "one", "x": 1}, {"list": "two", "x": 1}]
    assert Cube(dats=d1, point_fns=[lambda d: {"x": 1}]).points == [{"list": "one", "x": 1}]
