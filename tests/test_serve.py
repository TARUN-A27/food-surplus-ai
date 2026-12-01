"""serve.py hands the Streamlit app to an ASGI server, as Vercel's Python runtime does.

The server runs in its own process: building a Streamlit `App` pins process-wide settings, which
the other tests must not inherit.
"""

import ast
import json
import os
import socket
import subprocess
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get(url):
    with urllib.request.urlopen(url, timeout=5) as reply:
        return reply.status, reply.read().decode()


@pytest.mark.parametrize("lifespan", ["on", "off"])
def test_the_web_entry_point_answers_with_or_without_a_startup_event(lifespan, tmp_path):
    # Vercel's runtime may send no startup event: the page must still be served.
    port = free_port()
    env = {
        **os.environ,
        "FOOD_DB": str(tmp_path / "app.db"),
        "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
        "STREAMLIT_SERVER_FILE_WATCHER_TYPE": "none",
    }
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "serve:app", "--host", "127.0.0.1",
         "--port", str(port), "--lifespan", lifespan],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 60
        while True:
            try:
                health = get(f"http://127.0.0.1:{port}/_stcore/health")
                break
            except OSError:
                if time.time() > deadline or server.poll() is not None:
                    pytest.fail("the web entry point did not start")
                time.sleep(0.3)
        assert health == (200, "ok")
        status, page = get(f"http://127.0.0.1:{port}/")
        assert status == 200 and 'id="root"' in page
    finally:
        server.terminate()
        server.wait(15)


def test_a_home_folder_that_cannot_be_written_does_not_break_a_session_start(tmp_path):
    # Vercel's home folder is read-only, and Streamlit saves an install id there as each session
    # starts. When that failed, the session's first message was never sent: the page learned no
    # session id, so every reconnect signed the person out.
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    home = str(blocker / "home")  # nothing can be created below a file
    code = (
        "import serve\n"
        "from streamlit.runtime.metrics_util import Installation\n"
        "Installation.instance()\n"  # what Streamlit does as a session starts
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=90,
        env={**os.environ, "HOME": home, "USERPROFILE": home},
    )
    assert done.returncode == 0, done.stderr[-500:]


def test_serve_py_defines_the_app_object_vercel_looks_for():
    tree = ast.parse((ROOT / "serve.py").read_text(encoding="utf-8"))
    names = [t.id for node in tree.body if isinstance(node, ast.Assign) for t in node.targets
             if isinstance(t, ast.Name)]
    assert "app" in names


def test_pyproject_names_serve_as_the_entry_point_and_installs_the_database_driver():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["vercel"]["entrypoint"] == "serve:app"
    # Vercel installs the main dependencies only, so the Supabase driver must be among them.
    assert any(d.startswith("psycopg") for d in project["project"]["dependencies"])


def test_vercel_runs_next_to_the_database_and_leaves_out_what_it_does_not_need():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["regions"] == ["bom1"]  # Supabase is in Mumbai: every query is a round trip
    function = config["functions"]["serve.py"]
    assert function["maxDuration"] <= 300  # the free plan's limit
    assert "tests/**" in function["excludeFiles"] and "data/photos*/**" in function["excludeFiles"]


@pytest.mark.parametrize("name", [".env", ".env.*", "demo-logins.txt", "data/*.db", "data/photos*/"])
def test_secrets_and_local_data_are_never_uploaded_to_vercel(name):
    assert name in (ROOT / ".vercelignore").read_text(encoding="utf-8").splitlines()
