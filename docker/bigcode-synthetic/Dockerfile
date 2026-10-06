FROM --platform=linux/amd64 python:3.10-slim-bookworm@sha256:db6ee5170ebce0f4d165af242e8e77addc08bd9ffc37e8b1815752cf027aa4f8

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    MPLBACKEND=Agg \
    HOME=/tmp/home \
    XDG_CACHE_HOME=/tmp/cache \
    MPLCONFIGDIR=/tmp/matplotlib \
    PYTHONPATH=/app/vendor/bigcodebench

WORKDIR /app
COPY docker/bigcode-synthetic/requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: pip==24.3.1 > /app/pip-bootstrap.txt 2>&1 && \
    python -m pip --version >> /app/pip-bootstrap.txt && \
    python -m pip install --no-cache-dir --only-binary=:all: --report /app/pip-install-report.json -r /app/requirements.txt && \
    python -m pip freeze --all > /app/pip-freeze.txt && \
    python -m pip check > /app/pip-check.txt

COPY vendor/bigcodebench /app/vendor/bigcodebench
COPY scripts/bigcode_synthetic_preflight.py /app/preflight.py
COPY configs/bigcode-synthetic-fixtures.json /app/fixtures.json

# Network, read-only mounts, capabilities and resource ceilings are imposed by
# the workflow's docker run command. No fixture executes during image build.
USER 65534:65534
CMD ["python", "/app/preflight.py", "--fixtures", "/app/fixtures.json", "--output", "/out"]
