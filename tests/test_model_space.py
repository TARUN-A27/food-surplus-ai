"""The folder that hosts the model server holds everything the server needs, and nothing secret."""

import os
import subprocess
import sys
from pathlib import Path

from modelserver import build_space


def test_the_assembled_folder_starts_the_server_without_the_rest_of_the_project(tmp_path):
    out = tmp_path / "space"
    written = build_space.build(out)

    assert "Dockerfile" in written and "README.md" in written
    # Run from the folder alone, as the host does: every module the server imports must be in it,
    # and they must be the copies in it, not this project's.
    code = (
        "import modelserver.server as s, intake.speech as speech;"
        "print(s.__file__); print(speech.__file__)"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=out, capture_output=True, text=True, timeout=120,
        env={"SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONPATH": ""},
    )
    assert done.returncode == 0, done.stderr[-600:]
    where = done.stdout.splitlines()
    assert len(where) == 2 and all(Path(w).resolve().is_relative_to(out.resolve()) for w in where)


def test_the_host_settings_and_the_start_command_are_in_the_folder(tmp_path):
    build_space.build(tmp_path)
    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    docker = (tmp_path / "Dockerfile").read_text(encoding="utf-8")

    assert readme.startswith("---\n") and "sdk: docker" in readme and "app_port: 7860" in readme
    assert "modelserver.server:app" in docker and "7860" in docker


def test_no_secret_or_local_data_is_copied_to_the_host(tmp_path):
    names = build_space.build(tmp_path)
    assert not [n for n in names if n.startswith((".env", "data/", "tests/")) or n.endswith(".db")]
    for name in names:
        text = (tmp_path / name).read_text(encoding="utf-8", errors="ignore")
        assert "postgresql://" not in text and "demo-logins" not in text


def test_the_app_does_not_upload_the_model_server_to_vercel():
    lines = (Path(__file__).resolve().parent.parent / ".vercelignore").read_text().splitlines()
    assert "modelserver" in lines
