FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# System dependencies for Kokoro (espeak-ng), Media (ffmpeg), and Playwright Chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    espeak-ng \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch (<2.16 so spacy_curated_transformers retains torch.jit.script)
RUN pip install --no-cache-dir "torch>=2.5,<2.16" --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium \
    && python -m spacy download en_core_web_sm \
    && python -c "from kokoro import KPipeline; p = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M'); p.load_voice('am_michael'); p.load_voice('bm_lewis'); p.load_voice('bm_george')"

COPY . .

RUN mkdir -p /app/data /app/output /app/assets

CMD ["sh", "-c", "gunicorn 'app.web:create_app()' --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 --timeout 120"]


