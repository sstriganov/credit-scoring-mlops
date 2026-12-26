FROM python:3.12-slim-trixie AS base
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 DO_NOT_TRACK=1 EVIDENTLY_DO_NOT_TRACK=1
WORKDIR /app

FROM base AS dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix /install -r requirements.txt

FROM base AS ml
COPY requirements*.txt .
RUN pip install --no-cache-dir -r requirements-ml.txt
COPY .dvc/config .dvc/config
COPY dvc.yaml dvc.lock ./
COPY data data
COPY scoring scoring
COPY pipeline pipeline
COPY models models
ARG TRAINER_UID=10001
RUN test "$TRAINER_UID" -gt 0 \
    && useradd --uid "$TRAINER_UID" --user-group --create-home --shell /usr/sbin/nologin trainer \
    && mkdir runtime && chown -R trainer:trainer /app
ENV HOME=/home/trainer
USER trainer:trainer
CMD ["dvc", "repro"]

FROM base AS runtime
COPY --from=dependencies /install /usr/local
COPY scoring scoring
COPY models/manifest.json models/A.onnx models/B.onnx models/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=12s --retries=5 CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready',timeout=3)"
CMD ["python", "-m", "uvicorn", "scoring.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
