FROM node:22-bookworm-slim AS frontend
WORKDIR /build/web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.11-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NKT_WEB_HOST=0.0.0.0 \
    NKT_TABPFN_PYTHON=/opt/tabpfn/bin/python \
    NKT_TABPFN_CHECKPOINT=/models/tabpfn-v2-classifier.ckpt \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1
WORKDIR /app
COPY requirements.txt requirements-tabpfn.txt ./
RUN python -m venv /opt/web \
    && /opt/web/bin/pip install --no-cache-dir -r requirements.txt \
    && python -m venv /opt/tabpfn \
    && /opt/tabpfn/bin/pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
    && /opt/tabpfn/bin/pip install --no-cache-dir -r requirements-tabpfn.txt
COPY nkt_agent/ nkt_agent/
COPY --from=frontend /build/web/dist/ web/dist/
RUN useradd --system --uid 10001 --home-dir /nonexistent --no-create-home app
ENV HOME=/tmp
USER 10001
EXPOSE 8765
CMD ["/opt/web/bin/python", "-m", "nkt_agent.web_server"]
