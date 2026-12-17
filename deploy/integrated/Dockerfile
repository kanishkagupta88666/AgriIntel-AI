FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1 AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHON_DOTENV_DISABLED=1 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
COPY linux-amd64.lock /opt/linux-amd64.lock
RUN --mount=type=bind,source=wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-compile --no-index --only-binary=:all: --find-links=/wheels --require-hashes -r /opt/linux-amd64.lock && python -m pip check

FROM dependencies
WORKDIR /opt/product
COPY code/ /opt/
RUN groupadd --gid 10001 agri && useradd --no-create-home --uid 10001 --gid 10001 --home-dir /tmp/agri/home --shell /usr/sbin/nologin agri && \
    ln -s /usr/local /opt/runtime/.venv && mkdir -p /opt/runtime/data/models && \
    ln -s /tmp/agri/package /opt/runtime/data/models/s42-v2-a3ef88e10f7e && \
    chmod -R a+rX /opt/product /opt/runtime /opt/agent && chmod a+r /opt/*.json
ENV HOME=/tmp/agri/home
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=6s --start-period=300s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/healthz',timeout=4)"
ENTRYPOINT ["python", "-m", "integrated_start"]
