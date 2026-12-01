---
title: sur+ model server
emoji: 🍲
colorFrom: gray
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

The photo model (CLIP) and the voice model (Whisper) for sur+, behind a small web service.

It answers only requests that carry the secret in the Space setting `MODEL_SERVER_TOKEN`
(`Authorization: Bearer <secret>`), and it saves nothing: a photo or a recording is read in
memory and the answer sent back. `/health` says whether each model has loaded.
