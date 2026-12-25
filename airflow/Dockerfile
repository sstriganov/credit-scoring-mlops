FROM python:3.12-slim-bookworm AS deps
WORKDIR /opt/scoring
COPY requirements*.txt .
RUN python -m venv /opt/training && /opt/training/bin/pip install --no-cache-dir -r requirements-ml.txt

FROM apache/airflow:2.11.0-python3.12
COPY --from=deps /opt/training /opt/training
COPY --chown=airflow:root data /opt/scoring/data
COPY --chown=airflow:root models /opt/scoring/models
COPY --chown=airflow:root pipeline /opt/scoring/pipeline
COPY --chown=airflow:root scoring /opt/scoring/scoring
COPY --chown=airflow:root airflow/dags /opt/airflow/dags
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 DO_NOT_TRACK=1 EVIDENTLY_DO_NOT_TRACK=1
