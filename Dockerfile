# syntax=docker/dockerfile:1
FROM python:3.11-slim

# HF_HOME keeps the CLIP weights in one place that the image bakes and the app reads.
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    HLAI_PRELOAD_FOOD_MODEL=1 \
    HLAI_FOOD_BACKEND=clip \
    PORT=8000

WORKDIR /app

COPY requirements.txt requirements-ai.txt ./

# CPU wheels first, so pip cannot pull the multi-gigabyte CUDA build of torch.
RUN pip install --index-url https://download.pytorch.org/whl/cpu \
        torch==2.14.1+cpu torchvision==0.29.2+cpu \
 && pip install -r requirements.txt -r requirements-ai.txt

# Bake the CLIP weights into the image: without this the first food request spends
# a minute downloading ~580 MB before it can answer.
# This step needs the network, so the offline flags are set *after* it: with them on,
# from_pretrained fails on an empty cache. The model id is literal, not a shell variable.
RUN python -c "from transformers import CLIPModel, CLIPProcessor; \
CLIPModel.from_pretrained('openai/clip-vit-base-patch32'); \
CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32')"

# The bake pulls the weights twice (pytorch_model.bin and the safetensors copy). Keep one
# copy - the duplicate is ~580 MB - and prove the kept one still loads offline, so a
# future transformers release cannot silently break the image.
RUN python -c "import os, pathlib; hub = pathlib.Path(os.environ['HF_HOME'], 'hub'); \
[p.unlink() for p in hub.glob('models--*/snapshots/*/model.safetensors')]; \
referenced = {os.path.realpath(p) for p in hub.glob('models--*/snapshots/*/*') if p.is_symlink()}; \
[blob.unlink() for blob in hub.glob('blobs/*/*') if blob.is_file() and os.path.realpath(blob) not in referenced]" \
 && HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -c "from transformers import CLIPModel, CLIPProcessor; \
CLIPModel.from_pretrained('openai/clip-vit-base-patch32'); CLIPProcessor.from_pretrained('openai/clip-vit-base-patch32'); \
print('baked weights load offline')"

# Voice logging needs Whisper on disk. The runtime is offline (see below), so the
# model is downloaded here once into a plain directory the app can point at, then
# proved to load with the Hub switched off. `small` is 483 MB and handles Egyptian
# Arabic; `base` (145 MB) and `tiny` (76 MB) are the smaller options.
RUN python -c "from faster_whisper.utils import download_model; \
download_model('small', output_dir='/app/models/faster-whisper-small')" \
 && HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -c "from faster_whisper import WhisperModel; \
WhisperModel('/app/models/faster-whisper-small', device='cpu', compute_type='int8'); \
print('baked whisper loads offline')"

# Voice logging is on by default now that the model is in the image. Set
# HLAI_ASR_BACKEND=none to turn it off, or point HLAI_ASR_MODEL at another baked
# directory (base, tiny) to trade accuracy for a smaller footprint.
ENV HLAI_ASR_BACKEND=faster_whisper \
    HLAI_ASR_MODEL=/app/models/faster-whisper-small \
    HLAI_ASR_LANGUAGE=ar

# The weights are in the image now; nothing at runtime should reach the Hub.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

COPY app ./app

# Writable state lives here (sqlite). The photo dataset is deliberately not copied:
# the running service never reads it.
RUN mkdir -p /app/data/user_data /app/.cache/huggingface \
 && useradd --create-home --uid 10001 appuser \
 && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
    CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8000\")}/health')"

CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
