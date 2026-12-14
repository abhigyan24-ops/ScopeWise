FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    HF_HOME=/app/.cache/huggingface \
    GALENT_MODELS_CONFIG=configs/models_cloud.yaml \
    GALENT_MAX_HOSTED_CALLS=50

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements.txt

# Pre-cache embedding & reranker models at build time for instant cold start
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
    SentenceTransformer('BAAI/bge-small-en-v1.5'); \
    CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

COPY . /app
RUN sed -i 's/\r$//' /app/scripts/start_cloud.sh && chmod +x /app/scripts/start_cloud.sh

EXPOSE 7860 8000

CMD ["/app/scripts/start_cloud.sh"]
