FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS ui
WORKDIR /build
COPY src/frontend/package*.json ./
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; npm ci --no-audit --no-fund
COPY src/frontend/ .
RUN npm run build

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY deploy/sample.lock .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; pip install --no-cache-dir -r sample.lock && pip check
COPY . .
COPY --from=ui /build/dist src/frontend/dist
RUN chmod -R a+rX /app && mkdir -p logs/react-product && chown 10001 logs/react-product
USER 10001
ENV AGRI_CONTAINER=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp PYTHONPATH=/app/src
HEALTHCHECK --interval=30s --start-period=15s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/healthz',timeout=4)"
ENTRYPOINT ["python","-m","frontend.server","--sample","--demo-domain"]
