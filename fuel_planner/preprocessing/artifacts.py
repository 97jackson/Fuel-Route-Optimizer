import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from fuel_planner.preprocessing.normalizer import FuelDataError


def json_bytes(document):
    return (json.dumps(document, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def check_destinations(source: Path, *outputs: Path):
    resolved = [path.resolve() for path in outputs]
    if source.resolve() in resolved:
        raise FuelDataError("An output path points to the input file.")
    if len(resolved) != len(set(resolved)):
        raise FuelDataError("Output paths must be distinct.")


def write_atomic(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
