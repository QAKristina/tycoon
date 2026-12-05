# ---------------------------------------------------------------- build stage
FROM python:3.12-slim AS build
WORKDIR /build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY pyproject.toml README.md ./
COPY app ./app
COPY sim ./sim
RUN pip wheel --wheel-dir /wheels .

# ---------------------------------------------------------------- runtime stage
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TYCOON_DATABASE_URL=sqlite:////data/university_tycoon.db
WORKDIR /srv

RUN useradd --create-home --uid 10001 rector \
    && mkdir /data && chown rector /data
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
COPY app ./app
COPY sim ./sim
COPY frontend ./frontend
COPY hpc/results ./hpc/results

USER rector
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
