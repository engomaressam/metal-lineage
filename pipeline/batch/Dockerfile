# Image for the stem-separation tasks: CPU torch, Demucs and librosa only. The Demucs weights are baked in.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.5.1" "torchaudio==2.5.1"
RUN pip install --no-cache-dir demucs librosa soundfile numpy scipy pandas pyarrow numba
RUN python -c "from demucs.pretrained import get_model; m = get_model('htdemucs'); print(m.sources)"
ENV NUMBA_CACHE_DIR=/tmp/numba PYTHONUNBUFFERED=1 TQDM_DISABLE=1
WORKDIR /app
COPY scripts/ /app/scripts/
ENTRYPOINT ["bash", "/app/scripts/task.sh"]
