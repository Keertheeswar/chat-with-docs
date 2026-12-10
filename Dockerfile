# Two stages: build the React UI with Node, then run the API with Python and serve the built UI from it.
# The image has no model inside: it talks to an Ollama server (or any OpenAI-compatible API) over the network.

FROM node:20-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir . && pip install --no-cache-dir ".[ocr]" || echo "OCR extra skipped"
COPY eval/ eval/
COPY --from=ui /ui/dist frontend/dist
RUN useradd --create-home --uid 1000 app && mkdir -p /data && chown -R app /data /app
USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
CMD ["docchat", "serve", "--host", "0.0.0.0", "--port", "8000"]
