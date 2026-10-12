ARG ASSET_IMAGE
FROM ${ASSET_IMAGE}
USER root
ENV PYTHONPATH=/app/vendor/bigcodebench TZ=UTC OMP_NUM_THREADS=1 TF_ENABLE_ONEDNN_OPTS=0 TF_CPP_MIN_LOG_LEVEL=3 PYTHONHASHSEED=0
COPY vendor/bigcodebench /app/vendor/bigcodebench
COPY scripts/bigcode_selected_scorer.py scripts/bigcode_synthetic_preflight.py scripts/bigcode_scoring_runtime.py /app/
COPY configs/bigcode-child-status-fixtures.json /app/fixtures.json
USER 65534:65534
CMD ["python", "/app/bigcode_scoring_runtime.py", "--fixtures", "/app/fixtures.json", "--output", "/output"]
