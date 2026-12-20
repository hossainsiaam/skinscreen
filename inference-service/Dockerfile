# AI Inference Service
# Works on Hugging Face Spaces (Docker SDK, port 7860) and on any Docker host.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TF_CPP_MIN_LOG_LEVEL=2 \
    PORT=7860

# libgl/glib are needed by OpenCV even in headless mode on slim images
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces runs containers as user 1000
RUN useradd -m -u 1000 appuser
WORKDIR /home/appuser/app

COPY --chown=appuser requirements.txt .
# CPU-only PyTorch first (the normal Linux build adds several GB of GPU files)
RUN pip install --no-cache-dir "$(grep '^torch==' requirements.txt)" --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# CLIP photo check (v7): download it once while building, so the server needs no internet for it
ENV CLIP_MODEL_PATH=/opt/clip
RUN python -c "from transformers import CLIPModel, CLIPProcessor; n = 'openai/clip-vit-base-patch32'; \
CLIPModel.from_pretrained(n).save_pretrained('/opt/clip'); CLIPProcessor.from_pretrained(n).save_pretrained('/opt/clip')" \
    && chmod -R a+rX /opt/clip
# (chmod: the weights are saved readable by root only, but the service runs as appuser)

COPY --chown=appuser app ./app
COPY --chown=appuser models ./models

USER appuser

# Load the real CLIP next to TensorFlow, as the same user as the live service. If this fails,
# the build stops and the old container keeps running.
RUN python -c "from transformers import CLIPModel; import tensorflow, numpy as np; from app.gate_runtime import SemanticGate; \
p = SemanticGate('/opt/clip', device='cpu').probs([np.zeros((224, 224, 3), np.uint8)]); \
print('CLIP OK', round(float(sum(v[0] for v in p.values())), 3))"

EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
