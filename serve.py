"""The web entry point for a host that runs Python web apps, such as Vercel.

On a computer and in the Docker image the app still starts with `streamlit run app.py`. This
file only hands the same app to an ASGI server: uvicorn, or Vercel's Python runtime (the
entrypoint is named in pyproject.toml). Streamlit starts its engine on the first request when a
host sends no startup event, so nothing else is needed here.
"""

import os
import tempfile

# Vercel's home folder cannot be written, and Streamlit saves an install id there as each session
# starts. When that fails the session's first message is never sent: the page learns no session
# id, so every reconnect (Vercel cuts a connection every 5 minutes) signs the person out and
# leaves old elements on screen. /tmp can be written.
if not os.access(os.path.expanduser("~"), os.W_OK):
    os.environ["HOME"] = os.environ["USERPROFILE"] = tempfile.gettempdir()

from streamlit.starlette import App  # noqa: E402  (after the home folder is fixed)

app = App("app.py")  # a relative path is read from the folder the server runs in
