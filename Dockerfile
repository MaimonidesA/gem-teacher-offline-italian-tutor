# The same image runs with Docker Engine on Linux and with Docker Desktop on Windows.
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
LABEL org.opencontainers.image.title="Parliamo" \
      org.opencontainers.image.description="A language teacher that lives on your own computer"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PARLIAMO_CONTAINER=1 \
    PARLIAMO_RUNTIME=/opt/parliamo-runtime PARLIAMO_DATA=/var/lib/parliamo
RUN apt-get update && apt-get install -y --no-install-recommends openssl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home parliamo \
    && install -d -o parliamo -g parliamo "$PARLIAMO_RUNTIME" "$PARLIAMO_DATA"
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY teacher ./teacher
COPY web ./web
COPY resources ./resources
COPY scripts ./scripts
COPY LICENSE THIRD_PARTY_NOTICES.md ./
USER 10001:10001
EXPOSE 8765 9443
ENTRYPOINT ["python", "scripts/container_entrypoint.py"]
CMD ["serve"]
