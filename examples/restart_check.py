"""Compare a simulated status with an inert launcher fixture. Python 3.10+."""

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory


def inspect_sample(folder: Path, reported_state: str) -> dict:
    """Read a fixture's configured filename. Never execute its contents."""
    config = json.loads((folder / "sample.json").read_text(encoding="utf-8"))
    name = config["launcher"]
    if not isinstance(name, str) or not re.fullmatch(r"sample-[a-z]+[.]sh", name):
        raise ValueError("Expected a sample launcher filename")
    target = folder / name
    if target.is_symlink():
        raise ValueError("The example accepts only regular sample files")
    return {
        "reported_state": reported_state,
        "configured_file": "present" if target.is_file() else "missing",
    }


def replay() -> dict:
    """Hold the status and configuration fixed. Change one file between checks."""
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        launcher = folder / "sample-paper.sh"
        config = {"launcher": launcher.name}
        (folder / "sample.json").write_text(json.dumps(config), encoding="utf-8")
        launcher.write_text("# Inert fixture for the file check.\n", encoding="utf-8")
        status = "running"
        before = inspect_sample(folder, status)

        moved = launcher.rename(folder / "sample-kite.sh")
        moved_only = inspect_sample(folder, status)

        moved.rename(launcher)
        restored = inspect_sample(folder, status)
    return {"before": before, "moved": moved_only, "restored": restored,
            "restart_attempted": False}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
