"""Assemble the folder that hosts the model server.

    python -m modelserver.build_space ../sur-model-space

The folder holds the Dockerfile, a README with the settings Hugging Face reads, the server, and
the few modules of this project it needs. Push it as a Docker Space (see skill.md), or build it
on any Docker host. Nothing in it is secret: the shared secret is a setting of the host.
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# What modelserver/server.py imports, followed through (a test proves the list is complete).
FILES = [
    "modelserver/__init__.py",
    "modelserver/server.py",
    "intake/__init__.py",
    "intake/clip_scorer.py",
    "intake/model_client.py",
    "intake/once.py",
    "intake/photo_classifier.py",
    "intake/photo_head.py",
    "intake/photo_head.json",
    "intake/shelf_life.py",
    "intake/speech.py",
    "intake/spoken.py",
    "intake/text_parser.py",
]
AT_THE_TOP = {"modelserver/space/Dockerfile": "Dockerfile", "modelserver/space/README.md": "README.md"}


def build(target: Path) -> list[str]:
    """Copy everything into `target` (made if needed). Returns what was written."""
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for source, name in [*((f, f) for f in FILES), *AT_THE_TOP.items()]:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, destination)
        written.append(name)
    return written


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m modelserver.build_space <folder>")
    out = Path(sys.argv[1])
    print(f"Wrote {len(build(out))} files to {out.resolve()}")
