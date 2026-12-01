# The model server for sur+ (modelserver/server.py), as a Hugging Face Space (Docker) or any
# Docker host with about 6 GB of memory. Build the folder with: python -m modelserver.build_space
FROM python:3.12-slim

RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/user/.cache/huggingface
WORKDIR /home/user/app

# The processor build of PyTorch: smaller, and these hosts have no graphics card.
RUN pip install --no-cache-dir "torch>=2.15,<3" --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir "transformers~=5.24" "numpy~=2.5" "pillow~=13.0" \
    "starlette~=1.10" "uvicorn~=0.55"

COPY --chown=user . .

# Fetch both models while the image is built, so a Space that wakes up does not first download
# two gigabytes.
RUN python -c "from intake import clip_scorer, speech; clip_scorer._load_from(); speech._load_from()"

EXPOSE 7860
CMD ["uvicorn", "modelserver.server:app", "--host", "0.0.0.0", "--port", "7860"]
