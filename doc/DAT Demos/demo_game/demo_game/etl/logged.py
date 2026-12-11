"""`demo_game.etl.logged`: a stage that writes a log into its own folder."""
from pathlib import Path

from dvc_dat import Dat
from dvc_dat import dat


@dat.fn
def train(rev, *, game: str, path: Path) -> Dat:
    (path / "train.log").write_text(f"trained on {game}\n")
    return Dat(path)
