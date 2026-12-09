# The same Linux image runs on Linux Docker Engine and Windows Docker Desktop.
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c AS whisper-build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN curl --fail --location --retry 3 https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.6 -o whisper.tar.gz \
    && echo '7ab15dc88022d2425ad94dcffd8abbf1b6d7018089b4e48d6b40780738e0b445  whisper.tar.gz' | sha256sum --check \
    && tar -xzf whisper.tar.gz --strip-components=1 \
    && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_CURL=OFF \
    && cmake --build build --target whisper-cli -j2 \
    && mkdir -p /output/bin /output/lib \
    && cp build/bin/whisper-cli /output/bin/ \
    && find build -name '*.so*' -exec cp -L '{}' /output/lib/ ';' \
    && cp LICENSE /output/LICENSE

FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
LABEL org.opencontainers.image.title="Parliamo portable" \
      org.opencontainers.image.description="Local Italian teacher with isolated speech and Ollama storage"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PARLIAMO_RUNTIME=/opt/parliamo-runtime PARLIAMO_DATA=/var/lib/parliamo \
    PARLIAMO_CONTAINER=1 PARLIAMO_PIPER_THREADS=2 OMP_NUM_THREADS=2
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates ffmpeg libgomp1 openssl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home parliamo \
    && mkdir -p /opt/parliamo-runtime /var/lib/parliamo \
    && chown parliamo:parliamo /opt/parliamo-runtime /var/lib/parliamo
WORKDIR /app
COPY requirements-portable.txt ./
RUN python -m pip install --no-cache-dir -r requirements-portable.txt
COPY --from=whisper-build /output /opt/whisper
COPY teacher ./teacher
COPY web ./web
COPY resources ./resources
COPY scripts ./scripts
COPY LICENSE THIRD_PARTY_NOTICES.md ./
USER 10001:10001
EXPOSE 8765 9443
ENTRYPOINT ["python", "scripts/container_entrypoint.py"]
CMD ["serve"]
