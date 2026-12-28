# Build the optional React studio, then serve it with the read-only API and legacy UI.
FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package.json
RUN npm --prefix frontend install --no-audit --no-fund
COPY frontend/ frontend/
COPY retailiq/static/lab-helpers.mjs retailiq/static/lab.css retailiq/static/
RUN npm --prefix frontend run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY retailiq/ retailiq/
COPY results/ results/
COPY --from=frontend-build /build/frontend/dist frontend/dist
RUN useradd --create-home --uid 10001 retailiq
USER retailiq
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).read()"
CMD ["python","-m","uvicorn","retailiq.app:app","--host","0.0.0.0","--port","8000"]
