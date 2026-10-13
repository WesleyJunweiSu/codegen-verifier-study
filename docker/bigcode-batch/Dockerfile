ARG ASSET_IMAGE
FROM ${ASSET_IMAGE}
USER root
ENV PYTHONPATH=/app/vendor/bigcodebench:/app/src TZ=UTC OMP_NUM_THREADS=1 TF_ENABLE_ONEDNN_OPTS=0 TF_CPP_MIN_LOG_LEVEL=3 PYTHONHASHSEED=0
COPY vendor/bigcodebench /app/vendor/bigcodebench
COPY src/verifier_study /app/src/verifier_study
COPY scripts/bigcode_selected_scorer.py scripts/bigcode_synthetic_preflight.py scripts/bigcode_scoring_runtime.py scripts/bigcode_score_batch.py scripts/bigcode_transport.py scripts/bigcode_batch_integration.py /app/
COPY configs/bigcode-batch-fixture.json /app/fixture.json
USER 65534:65534
CMD ["python", "/app/bigcode_batch_integration.py", "--fixture", "/app/fixture.json", "--output", "/output"]
