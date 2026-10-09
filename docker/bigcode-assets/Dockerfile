ARG LIBRARY_IMAGE
FROM ${LIBRARY_IMAGE}

# The workflow builds the frozen library image first and bounds both builds together.
# This layer installs only fixed generic assets; it never executes a probe or task.
USER root
COPY scripts/bigcode_asset_build.py /app/asset-build.py
COPY configs/bigcode-assets.json /app/assets.json
RUN BIGCODE_ASSET_BUILD=1 python /app/asset-build.py --config /app/assets.json --output /app/asset-metadata

ENV NLTK_DATA=/opt/nltk_data \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
COPY scripts/bigcode_asset_preflight.py /app/asset-preflight.py
COPY scripts/bigcode_library_preflight.py /app/library_preflight.py

# The parent preserves all 82 pip pins and thread/cache settings.
# Runtime read-only mounts, no network, CPU/memory/PID limits are workflow-enforced.
USER 65534:65534
CMD ["python", "/app/asset-preflight.py", "--assets", "/app/assets.json", "--output", "/output"]
