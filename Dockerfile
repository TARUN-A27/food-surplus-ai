# sur+ for a Docker host (Render, Railway, ...): logins on, no photo model, no local text model.
# The database address comes from the host's FOOD_DB setting, never from this image.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 \
    FOOD_AUTH=on FOOD_TEXT_MODEL=off \
    PATH="/app/.venv/bin:$PATH"

RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Only what the app needs: the Supabase driver, not PyTorch (the photo extra) or the tests.
RUN uv sync --frozen --no-dev --extra cloud --no-install-project
COPY . .
RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8501
# The host sets PORT; .streamlit/config.toml keeps localhost for a laptop, so say 0.0.0.0 here.
CMD ["sh", "-c", "exec streamlit run app.py --server.address 0.0.0.0 --server.port ${PORT:-8501} --server.headless true --browser.gatherUsageStats false"]
