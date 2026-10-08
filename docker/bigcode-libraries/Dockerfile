FROM --platform=linux/amd64 python:3.10-slim-bookworm@sha256:db6ee5170ebce0f4d165af242e8e77addc08bd9ffc37e8b1815752cf027aa4f8

# Dependency construction only. The workflow bounds build time to 540 seconds.
# Probes run later with no network, read-only root, resource ceilings and nonroot UID.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=30 \
    PIP_RETRIES=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    TF_NUM_INTRAOP_THREADS=1 \
    TF_NUM_INTEROP_THREADS=1 \
    CUDA_VISIBLE_DEVICES=-1 \
    MPLBACKEND=Agg \
    HOME=/tmp/home \
    XDG_CACHE_HOME=/tmp/cache \
    MPLCONFIGDIR=/tmp/matplotlib \
    KERAS_HOME=/tmp/keras \
    NLTK_DATA=/tmp/nltk_data

WORKDIR /app
COPY docker/bigcode-libraries/requirements.txt /app/requirements.txt
COPY docker/bigcode-libraries/constraints.txt /app/constraints.txt

RUN python -m pip install --no-cache-dir --only-binary=:all: pip==24.3.1 && \
    python -m pip --version > /app/pip-bootstrap.txt && \
    python -m pip install --no-cache-dir --only-binary=:all: \
        --report /app/pip-build-tools-report.json -c /app/constraints.txt \
        setuptools==68.2.2 wheel==0.41.2

# Sole source-build exception, preserving the exact upstream Flask-Mail version.
# Source URL, byte length and SHA256 were read from official PyPI release metadata.
# No downloaded package code runs on the host; the wheel builds inside this image.
RUN python -c "import hashlib,json,pathlib,urllib.request; p=pathlib.Path('/app/flask-mail-build'); p.mkdir(); u='https://files.pythonhosted.org/packages/05/2f/6a545452040c2556559779db87148d2a85e78a26f90326647b51dc5e81e9/Flask-Mail-0.9.1.tar.gz'; b=urllib.request.urlopen(u,timeout=30).read(45655); h=hashlib.sha256(b).hexdigest(); assert len(b)==45654 and h=='22e5eb9a940bf407bcf30410ecc3708f3c56cc44b29c34e1726fe85006935f41','Flask-Mail source integrity mismatch'; (p/'Flask-Mail-0.9.1.tar.gz').write_bytes(b); (p/'source.json').write_text(json.dumps({'url':u,'bytes':len(b),'sha256':h,'version':'0.9.1','metadata_url':'https://pypi.org/pypi/Flask-Mail/0.9.1/json'},indent=2)+'\n',encoding='utf-8')" && \
    python -m pip wheel --no-cache-dir --no-index --no-build-isolation --no-deps \
        --wheel-dir /app/flask-mail-build/wheels \
        /app/flask-mail-build/Flask-Mail-0.9.1.tar.gz \
        > /app/flask-mail-build/build.log 2>&1 || \
    { if [ -f /app/flask-mail-build/build.log ]; then cat /app/flask-mail-build/build.log; fi; exit 1; }

RUN cat /app/flask-mail-build/build.log && \
    python -c "import hashlib,json,pathlib; p=pathlib.Path('/app/flask-mail-build'); w=list((p/'wheels').glob('*.whl')); assert len(w)==1,'Expected one Flask-Mail wheel'; b=w[0].read_bytes(); (p/'wheel.json').write_text(json.dumps({'filename':w[0].name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'source_manifest':'source.json','build_tools':{'setuptools':'68.2.2','wheel':'0.41.2','pip':'24.3.1'},'build_isolation':False,'dependencies_built':False},indent=2)+'\n',encoding='utf-8')" && \
    python -m pip install --no-cache-dir --only-binary=:all: \
        --find-links /app/flask-mail-build/wheels \
        --report /app/pip-install-report.json \
        -r /app/requirements.txt -c /app/constraints.txt && \
    python -m pip freeze --all > /app/pip-freeze.txt && \
    { python -m pip check > /app/pip-check.txt 2>&1 || { cat /app/pip-check.txt; exit 1; }; }

# Check installed distribution metadata without importing any third-party module.
# Reject unpinned transitive additions instead of silently expanding the environment.
RUN python -c "import importlib.metadata as m,json,pathlib,re; norm=lambda n:re.sub(r'[-_.]+','-',n).lower(); lines=(pathlib.Path('/app/requirements.txt').read_text()+'\n'+pathlib.Path('/app/constraints.txt').read_text()).splitlines(); pairs=[re.fullmatch(r'([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)',s.strip()) for s in lines if s.strip() and not s.lstrip().startswith('#')]; assert all(pairs),'Non-fixed dependency specification'; expected={norm(v.group(1)):v.group(2) for v in pairs}; installed={norm(d.metadata['Name']):d.version for d in m.distributions()}; mismatches={n:{'actual':v,'expected':expected.get(n)} for n,v in installed.items() if expected.get(n)!=v}; pathlib.Path('/app/pin-audit.json').write_text(json.dumps({'installed':installed,'mismatches':mismatches,'scope':'distribution metadata only; no import or operation probes'},indent=2)+'\n',encoding='utf-8'); assert not mismatches,'Unexpected or unpinned installed distributions'"

# No corpora, OCR engine, private benchmark data, reference solutions or tests.
# Missing NLTK stopwords / Tesseract are explicit blocked_asset probe outcomes.
COPY scripts/bigcode_library_preflight.py /app/preflight.py
COPY configs/bigcode-library-probes.json /app/probes.json

USER 65534:65534
CMD ["python", "/app/preflight.py", "--probes", "/app/probes.json", "--output", "/out"]
